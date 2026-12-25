// keryx variant 19
module led_counter(input wire clk, input wire rst_n, output wire [3:0] led);
  reg [23:0] count;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin count <= 0; led <= 0; end
    else begin count <= count + 1; if (count == 24'hffffff) led <= led + 1; end
  end
endmodule
