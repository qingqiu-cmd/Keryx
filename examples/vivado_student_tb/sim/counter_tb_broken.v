`timescale 1ns/1ps
module counter_tb;
    reg clk = 0;
    reg rst_n = 0;
    reg en = 0;
    wire [7:0] count;

    counter uut(
        .clock(clk),      // BUG: the design port is named clk
        .rst_n(rst_n),
        .en(en),
        .count(count)
    );

    always #5 clk = ~clk;

    initial begin
        #20 rst_n = 1;
        #10 en = 1;
        #100 $finish;
    end
endmodule
