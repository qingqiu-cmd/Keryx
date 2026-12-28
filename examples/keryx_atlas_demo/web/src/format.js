export function formatPrice(value) {
  return `$${Number(value).toFixed(2)}`;
}

export function parseQuantity(value) {
  return parseInt(value);
}

export function isZero(value) {
  return value == 0;
}
