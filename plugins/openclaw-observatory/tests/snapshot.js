// structuredClone silently drops symbol-keyed transcript metadata. Verify the
// snapshot against the untouched event before using it as a mutation oracle.
export function snapshot(value) {
  if (!value || typeof value !== "object") return value;
  const copy = Array.isArray(value) ? [] : Object.create(Object.getPrototypeOf(value));
  for (const key of Reflect.ownKeys(value)) {
    const descriptor = Object.getOwnPropertyDescriptor(value, key);
    if ("value" in descriptor) descriptor.value = snapshot(descriptor.value);
    Object.defineProperty(copy, key, descriptor);
  }
  return copy;
}
