struct Shape {
    virtual double area() const = 0;
    virtual ~Shape() = default;
};

struct Circle : Shape {
    double r = 1.0;
    double area() const override { return 3.14159 * r * r; }
    ~Circle() override { /* release GPU resource */ }
};
