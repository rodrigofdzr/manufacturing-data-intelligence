// Creates an element. Text is always added as text, never as HTML, because a file can contain anything.

export function createElement(tag, properties = {}, ...children) {
  const element = Object.assign(document.createElement(tag), properties);
  element.append(...children);
  return element;
}
