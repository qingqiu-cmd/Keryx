import test from "node:test";
import assert from "node:assert/strict";

import { Cart } from "../src/cart.js";

test("concurrent addItem calls preserve both items", async () => {
  const storage = {
    async save() {
      await new Promise((resolve) => setTimeout(resolve, 20));
    },
  };
  const cart = new Cart(storage);
  await Promise.all([cart.addItem("a"), cart.addItem("b")]);
  assert.deepEqual(cart.items, ["a", "b"]);
});
