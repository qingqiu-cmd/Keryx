#include "../include/ring_buffer.hpp"

#include <algorithm>
#include <stdexcept>

RingBuffer::RingBuffer(std::size_t capacity) : values_(capacity) {}

void RingBuffer::push(int value) {
    if (values_.empty()) {
        return;
    }
    values_[head_] = value;
    head_ = (head_ + 1) % values_.size();
}

std::size_t RingBuffer::size() const {
    return values_.size();
}

int RingBuffer::capacity() const {
    return static_cast<int>(values_.size());
}

int normalize_capacity(int capacity) {
    return std::max(capacity, 1);
}
