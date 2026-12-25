// keryx variant 10
struct Shape {
    virtual double area() const = 0;
};

struct Circle : Shape {
    double r = 1.0;
    double area() const override { return 3.14159 * r * r; }
    ~Circle() { /* release GPU resource */ }
};
