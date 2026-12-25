// keryx variant 13
module child(input wire [3:0] a, output wire [3:0] y); assign y = a; endmodule
module top(input wire [7:0] a, output wire [7:0] y);
  child u_child(.a(a), .y(y));
endmodule
