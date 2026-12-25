// keryx variant 25
module counter(input wire clk, input wire rst_n, output reg [7:0] q);
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) q = 0;
    else q = q + 1;
  end
endmodule
