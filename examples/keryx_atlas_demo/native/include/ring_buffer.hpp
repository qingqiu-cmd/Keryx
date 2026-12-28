#pragma once

#include <cstddef>
#include <vector>

class RingBuffer {
public:
    explicit RingBuffer(std::size_t capacity);
    void push(int value);
    std::size_t size() const;
    int capacity() const;

private:
    std::vector<int> values_;
    std::size_t head_ = 0;
};

int normalize_capacity(int capacity);
