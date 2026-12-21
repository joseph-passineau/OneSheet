/* Build the lines of a notice on the display. */

import { createElement } from "./elements.js";

export function createNoticeCode(code) {
  return createElement("strong", "notice__code", code);
}

export function createNoticeLine(line) {
  const paragraph = createElement("p", null, line.text);
  if (line.address !== null && line.address !== undefined) {
    paragraph.append(createElement("strong", null, line.address));
  }
  if (line.code !== null && line.code !== undefined) {
    paragraph.append(createNoticeCode(line.code));
  }
  return paragraph;
}
