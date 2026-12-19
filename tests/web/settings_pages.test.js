import assert from "node:assert/strict";
import { test } from "node:test";
import { createSettingsPage } from "../../src/onesheet/web/static/settings.js";
import { createPlayingSettingsScreen } from "../../src/onesheet/web/static/settings_playing.js";
import {
  createProtectionSettingsScreen,
  MISSING_TIME_ERROR,
  SAME_TIME_ERROR,
} from "../../src/onesheet/web/static/settings_protection.js";

class FakeField {
  constructor(value = "") {
    this.value = value;
    this.checked = false;
    this.hidden = false;
    this.textContent = "";
    this.className = "";
    this.listeners = [];
  }

  matches(selector) {
    return selector.split(",").some((part) => {
      const name = part.trim();
      return name.startsWith(".") && this.className.split(" ").includes(name.slice(1));
    });
  }
}

class FakeRoot {
  constructor(fields) {
    this.fields = fields;
    this.listeners = [];
  }

  querySelector(selector) {
    return this.fields[selector] ?? null;
  }

  addEventListener(type, listener) {
    if (type === "change") this.listeners.push(listener);
  }

  fireChange(target) {
    for (const listener of this.listeners) listener({ target });
  }
}

function field(selector, value = "") {
  const item = new FakeField(value);
  item.className = selector.slice(1);
  return item;
}

async function flush() {
  await new Promise((resolve) => setImmediate(resolve));
  await new Promise((resolve) => setImmediate(resolve));
}

function playingSetup() {
  const fields = {
    ".playing-other": field(".playing-other"),
    ".playing-minutes": field(".playing-minutes", "10"),
  };
  fields[".playing-other"].checked = true;
  const companion = new FakeRoot(fields);
  const error = new FakeField();
  error.hidden = true;
  return { fields, companion, error };
}

function protectionSetup() {
  const fields = {
    ".protection-shift": field(".protection-shift"),
    ".protection-dim": field(".protection-dim", "playing"),
    ".protection-dark": field(".protection-dark", "120"),
    ".protection-night": field(".protection-night"),
    ".protection-from": field(".protection-from", "23:00"),
    ".protection-to": field(".protection-to", "07:00"),
    ".hours": new FakeField(),
  };
  fields[".protection-shift"].checked = true;
  fields[".protection-night"].checked = true;
  fields[".hours"].hidden = false;
  const companion = new FakeRoot(fields);
  const error = new FakeField();
  error.hidden = true;
  return { fields, companion, error };
}

const PLAYING = { other_posters: true, minutes_per_poster: 10 };
const PROTECTION = {
  shift: true,
  dim: "playing",
  dark_after_minutes: 120,
  night: true,
  night_from: "23:00",
  night_to: "07:00",
};

function stubFetch({ playing = PLAYING, protection = PROTECTION, failPut = false } = {}) {
  const puts = [];
  globalThis.fetch = async (url, options = {}) => {
    if (options.method !== "PUT") {
      return { ok: true, json: async () => ({ values: { idle: {}, playing, protection } }) };
    }
    puts.push({ url, body: JSON.parse(options.body) });
    if (failPut) {
      return {
        ok: false,
        json: async () => ({ detail: "Could not save the setting. Try again." }),
      };
    }
    return { ok: true, json: async () => ({}) };
  };
  return puts;
}

test("a failed playing save goes back to the saved value and says so", async () => {
  const { fields, companion, error } = playingSetup();
  const puts = stubFetch({ failPut: true });
  const screen = createPlayingSettingsScreen({ companion, errorElement: error });
  await screen.load();

  fields[".playing-minutes"].value = "20";
  companion.fireChange(fields[".playing-minutes"]);
  await flush();

  assert.equal(puts.length, 1);
  assert.equal(puts[0].url, "/api/settings/playing");
  assert.deepEqual(puts[0].body, { other_posters: true, minutes_per_poster: 20 });
  assert.equal(fields[".playing-minutes"].value, "10");
  assert.equal(error.hidden, false);
  assert.equal(error.textContent, "Could not save the setting. Try again.");
});

test("a failed protection save goes back to the saved value and shows the times", async () => {
  const { fields, companion, error } = protectionSetup();
  const puts = stubFetch({ failPut: true });
  const screen = createProtectionSettingsScreen({ companion, errorElement: error });
  await screen.load();

  fields[".protection-night"].checked = false;
  companion.fireChange(fields[".protection-night"]);
  await flush();

  assert.equal(puts.length, 1);
  assert.equal(puts[0].url, "/api/settings/protection");
  assert.equal(puts[0].body.night, false);
  assert.equal(fields[".protection-night"].checked, true);
  assert.equal(fields[".hours"].hidden, false);
  assert.equal(error.hidden, false);
  assert.equal(error.textContent, "Could not save the setting. Try again.");
});

test("turning night hours off hides the two time fields", async () => {
  const { fields, companion, error } = protectionSetup();
  const puts = stubFetch();
  const screen = createProtectionSettingsScreen({ companion, errorElement: error });
  await screen.load();

  fields[".protection-night"].checked = false;
  companion.fireChange(fields[".protection-night"]);
  await flush();

  assert.equal(puts.length, 1);
  assert.equal(fields[".hours"].hidden, true);
  assert.equal(fields[".protection-night"].checked, false);
  assert.equal(error.hidden, true);
});

test("equal or emptied night times are not sent and the field goes back", async () => {
  const { fields, companion, error } = protectionSetup();
  const puts = stubFetch();
  const screen = createProtectionSettingsScreen({ companion, errorElement: error });
  await screen.load();

  fields[".protection-to"].value = "23:00";
  companion.fireChange(fields[".protection-to"]);
  await flush();
  assert.equal(puts.length, 0);
  assert.equal(fields[".protection-to"].value, "07:00");
  assert.equal(error.hidden, false);
  assert.equal(error.textContent, SAME_TIME_ERROR);

  error.hidden = true;
  fields[".protection-from"].value = "";
  companion.fireChange(fields[".protection-from"]);
  await flush();
  assert.equal(puts.length, 0);
  assert.equal(fields[".protection-from"].value, "23:00");
  assert.equal(error.hidden, false);
  assert.equal(error.textContent, MISSING_TIME_ERROR);
});

test("a settings page loads, saves changes and refuses values with one helper", async () => {
  const customField = field(".custom", "one");
  const companion = new FakeRoot({ ".custom": customField });
  const error = new FakeField();
  error.hidden = true;
  const puts = [];
  globalThis.fetch = async (url, options = {}) => {
    if (options.method !== "PUT") {
      return { ok: true, json: async () => ({ values: { custom: { value: "one" } } }) };
    }
    puts.push({ url, body: JSON.parse(options.body) });
    return { ok: true, json: async () => ({}) };
  };
  const page = createSettingsPage({
    companion,
    errorElement: error,
    page: "custom",
    selector: ".custom",
    read: (root) => ({ value: root.querySelector(".custom").value }),
    write: (root, values) => {
      root.querySelector(".custom").value = values.value;
    },
    refuse: (values) => (values.value === "no" ? "That value is refused." : null),
  });
  await page.load();

  customField.value = "two";
  companion.fireChange(customField);
  await flush();
  assert.deepEqual(puts, [{ url: "/api/settings/custom", body: { value: "two" } }]);

  customField.value = "no";
  companion.fireChange(customField);
  await flush();
  assert.equal(puts.length, 1);
  assert.equal(customField.value, "two");
  assert.equal(error.textContent, "That value is refused.");
});
