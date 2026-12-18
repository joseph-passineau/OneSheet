/* Searching for a title and picking one from the results. */

import {
  CHANGE_ERROR,
  createElement,
  posterNode,
  responseError,
  sendChange,
  sentence,
} from "./elements.js";
import { createSearchController } from "./search.js";

const SEARCH_ERROR = "Could not search for a title. Try again.";

async function pickOption(context, button, option, errorElement) {
  if (context.isBusy()) return;
  context.setBusy(true);
  button.disabled = true;
  errorElement.hidden = true;
  try {
    await sendChange("/api/pick", { kind: option.kind, tmdb_id: option.tmdb_id });
    context.searchField.value = "";
    context.searchController.input("");
    window.location.hash = "#now";
  } catch (error) {
    errorElement.textContent = sentence(error, CHANGE_ERROR);
    errorElement.hidden = false;
  } finally {
    context.setBusy(false);
  }
}

function optionItem(context, option, errorElement) {
  const item = createElement("li");
  const button = createElement("button", "result");
  button.type = "button";
  button.disabled = context.isBusy();
  const name = createElement("b", null, option.name);
  const label = createElement("span");
  label.append(name, document.createTextNode(option.meta));
  button.append(posterNode(option.poster_url), label);
  button.addEventListener("click", () => pickOption(context, button, option, errorElement));
  item.append(button);
  return item;
}

function renderSearchResults(context, results) {
  context.searchError.hidden = true;
  context.searchResults.replaceChildren(
    ...results.map((item) => optionItem(context, item, context.searchError)),
  );
  context.searchNoResults.hidden = results.length > 0;
}

function showSearchError(context, error) {
  context.searchResults.replaceChildren();
  context.searchNoResults.hidden = true;
  context.searchError.textContent = sentence(error, SEARCH_ERROR);
  context.searchError.hidden = false;
}

function clearSearch(context) {
  context.searchResults.replaceChildren();
  context.searchNoResults.hidden = true;
  context.searchError.hidden = true;
}

async function requestSearch(term) {
  const response = await fetch(`/api/search?name=${encodeURIComponent(term)}`);
  if (!response.ok) throw new Error(await responseError(response, SEARCH_ERROR));
  return response.json();
}

export function createPicker({
  searchField,
  searchResults,
  searchNoResults,
  searchError,
  isBusy,
  setBusy,
}) {
  const context = {
    searchField,
    searchResults,
    searchNoResults,
    searchError,
    isBusy,
    setBusy,
    searchController: null,
  };
  context.searchController = createSearchController({
    search: requestSearch,
    onResults: (results) => renderSearchResults(context, results),
    onError: (error) => showSearchError(context, error),
    onClear: () => clearSearch(context),
    schedule: (callback, delay) => window.setTimeout(callback, delay),
    cancel: (timerId) => window.clearTimeout(timerId),
  });
  return {
    optionItem: (option, errorElement) => optionItem(context, option, errorElement),
    input(value) {
      context.searchController.input(value);
    },
  };
}
