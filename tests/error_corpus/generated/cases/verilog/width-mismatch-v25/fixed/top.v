module child(input wire [3:0] a, output wire [3:0] y); assign y = a; endmodule
module top(input wire [7:0] a, output wire [7:0] y);
  wire [3:0] child_y;
  child u_child(.a(a[3:0]), .y(child_y));
  assign y = {4'b0, child_y};
endmodule
