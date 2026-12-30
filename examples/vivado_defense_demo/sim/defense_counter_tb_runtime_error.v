`timescale 1ns/1ps
module defense_counter_tb;
    reg clk = 0;
    reg rst_n = 0;
    reg en = 0;
    wire [7:0] count;

    defense_counter uut(
        .clk(clk),
        .rst_n(rst_n),
        .en(en),
        .count(count)
    );

    always #5 clk = ~clk;

    initial begin
        #20 rst_n = 1;
        #10 en = 1;
        #10 $error("RUNTIME_BOOM: counter check failed");
        #100 $finish;
    end
endmodule
