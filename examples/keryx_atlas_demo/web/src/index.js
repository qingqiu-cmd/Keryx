import { format_price } from "./format.js";

const label = format_price("12.5");
document.querySelector("#price")?.setAttribute("data-price", label);
