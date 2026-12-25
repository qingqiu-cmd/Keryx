// keryx variant 23
const counter = {
  value: 0,
  start() {
    setTimeout(function () {
      this.value += 1;
      console.log(this.value);
    }, 10);
  },
};
counter.start();
