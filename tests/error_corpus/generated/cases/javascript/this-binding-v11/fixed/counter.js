const counter = {
  value: 0,
  start() {
    setTimeout(() => {
      this.value += 1;
      console.log(this.value);
    }, 10);
  },
};
counter.start();
