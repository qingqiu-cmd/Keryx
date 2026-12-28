/** Front-end cart model. */
export class Cart {
  constructor(storage) {
    this.storage = storage;
    this.items = [];
  }

  async addItem(item) {
    const next = [...this.items, item];
    await this.storage.save(next);
    this.items = next;
    return next;
  }

  async clear() {
    this.items = [];
    await this.storage.save([]);
  }
}
