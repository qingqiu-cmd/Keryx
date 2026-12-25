"""Verified sample templates for the offline demonstration engine.

These snippets are not intended to replace a language model. They make the
project runnable and demonstrable without an API key, and they serve as a
quality baseline: every snippet is syntactically valid and includes a small
executable example. Real, open-ended requirements should use LLM mode.
"""

from __future__ import annotations

import textwrap


def _code(text: str) -> str:
    return textwrap.dedent(text).strip()


TASK_INFO: dict[str, dict] = {
    "binary_search": {
        "title": "二分查找",
        "summary": (
            "在升序数组中用双指针不断缩小搜索区间：mid 使用 left + (right - left) // 2 "
            "可以避免大数相加溢出。查找成功返回下标，否则返回 -1。"
        ),
        "complexity": "时间 O(log n)，空间 O(1)。",
        "notes": {
            "javascript": "JavaScript 版本在文件末尾用 module.exports 导出函数，便于 Jest 测试；浏览器环境会自动跳过该判断。",
            "cpp": "C++ 版本搜索区间使用左闭右闭的 [left, right]，示例 main 被 KERYX_TEST 宏保护，便于复用为测试目标。",
        },
        "follow_ups": [
            "为这段代码生成单元测试",
            "审查边界条件和溢出风险",
            "生成 API 文档",
        ],
    },
    "quick_sort": {
        "title": "快速排序",
        "summary": (
            "使用最后一个元素作为 pivot 做原地分区，再递归排序左右区间。平均时间复杂度为 "
            "O(n log n)，加入随机 pivot 可以减少有序输入导致的最坏情况。"
        ),
        "complexity": "平均时间 O(n log n)，最坏 O(n²)，递归栈平均 O(log n)。",
        "notes": {
            "python": "Python 版本返回排序后的同一个列表，既支持原地排序，也方便在测试中直接写断言。",
            "cpp": "C++ 版本接收 vector 引用并原地排序；示例 main 被 KERYX_TEST 宏保护。",
        },
        "follow_ups": [
            "把 pivot 改成随机选择并说明原因",
            "生成边界用例测试",
            "比较归并排序和快速排序",
        ],
    },
    "fibonacci": {
        "title": "斐波那契数列",
        "summary": (
            "用滚动变量自底向上计算第 n 个斐波那契数，避免递归的指数级重复计算。"
            "定义 F(0)=0，F(1)=1。"
        ),
        "complexity": "时间 O(n)，额外空间 O(1)。",
        "notes": {
            "javascript": "JavaScript 版本使用 BigInt，避免 Number 在较大 n 时丢失精度。",
            "java": "Java 版本使用 BigInteger，可以计算超过 long 范围的项。",
            "cpp": "C++ 版本使用 unsigned long long，n 超过 93 时可能溢出；工程中可改用大整数库或取模。",
        },
        "follow_ups": [
            "为什么递归版本会重复计算？",
            "生成包含非法输入的单元测试",
            "用空间换时间改写为记忆化递归",
        ],
    },
    "palindrome": {
        "title": "回文判断",
        "summary": (
            "左右指针向中间移动，跳过非字母数字字符并忽略大小写；发现不相等的字符立即返回 false。"
            "这样不需要额外创建规范化字符串。"
        ),
        "complexity": "时间 O(n)，空间 O(1)。",
        "notes": {
            "javascript": "JavaScript 版本按 ASCII 字母数字处理；如需支持中文等 Unicode 字符，可改用 /[\\p{L}\\p{N}]/u。",
            "cpp": "C++ 版本使用 std::isalnum，处理前需要把 char 转为 unsigned char，避免未定义行为。",
        },
        "follow_ups": [
            "为含标点和大小写的字符串生成测试",
            "解释双指针为什么不使用额外空间",
            "生成 API 文档",
        ],
    },
    "two_sum": {
        "title": "两数之和",
        "summary": (
            "遍历数组时用哈希表记录已经见过的值和下标；对当前值 x，检查 target - x 是否出现。"
            "找到时返回两个下标，否则返回空数组。"
        ),
        "complexity": "时间 O(n)，空间 O(n)。",
        "notes": {
            "python": "Python 版本使用 dict 作为哈希表，返回的列表始终是合法下标。",
            "cpp": "C++ 版本使用 unordered_map；如果要求返回字典序最小的下标对，需要额外比较或排序。",
        },
        "follow_ups": [
            "生成重复元素和空数组的测试",
            "如果数组已排序，如何做到 O(1) 额外空间？",
            "审查哈希碰撞和边界条件",
        ],
    },
    "lru_cache": {
        "title": "LRU 缓存",
        "summary": (
            "维护一个容量固定的键值缓存，get 会把命中的键标记为最新，put 会淘汰最久未使用的键。"
            "哈希表负责 O(1) 查找，有序结构负责 O(1) 维护使用顺序。"
        ),
        "complexity": "get/put 均为 O(1)（哈希表访问按均摊分析）。",
        "notes": {
            "python": "Python 版本基于 collections.OrderedDict，使用 move_to_end 和 popitem(last=False) 维护顺序。",
            "java": "Java 版本基于 access-order 的 LinkedHashMap，并在容量超限时手动淘汰最老条目。",
            "javascript": "JavaScript 版本利用 Map 保持插入顺序的特性：删除后重新插入即可把键移动到末尾。",
            "cpp": "C++ 版本使用 list + unordered_map，list 保存顺序，哈希表保存迭代器。",
        },
        "follow_ups": [
            "为什么 get 也算一次访问？",
            "生成覆盖容量为 1 的测试",
            "如果要求线程安全，需要改哪里？",
        ],
    },
}

TEMPLATES: dict[str, dict[str, str]] = {
    "binary_search": {
        "python": _code(
            '''
            from typing import List


            def binary_search(nums: List[int], target: int) -> int:
                """在升序数组 nums 中查找 target，返回下标；不存在时返回 -1。"""
                left, right = 0, len(nums) - 1
                while left <= right:
                    mid = left + (right - left) // 2
                    if nums[mid] == target:
                        return mid
                    if nums[mid] < target:
                        left = mid + 1
                    else:
                        right = mid - 1
                return -1


            if __name__ == "__main__":
                assert binary_search([-1, 0, 3, 5, 9, 12], 9) == 4
                assert binary_search([-1, 0, 3, 5, 9, 12], 2) == -1
                print("binary_search: 示例通过")
            '''
        ),
        "java": _code(
            '''
            public class BinarySearch {
                private BinarySearch() {
                }

                public static int binarySearch(int[] nums, int target) {
                    int left = 0;
                    int right = nums.length - 1;
                    while (left <= right) {
                        int mid = left + (right - left) / 2;
                        if (nums[mid] == target) {
                            return mid;
                        }
                        if (nums[mid] < target) {
                            left = mid + 1;
                        } else {
                            right = mid - 1;
                        }
                    }
                    return -1;
                }

                public static void main(String[] args) {
                    int[] nums = {-1, 0, 3, 5, 9, 12};
                    if (binarySearch(nums, 9) != 4) {
                        throw new AssertionError("binarySearch should return 4");
                    }
                    if (binarySearch(nums, 2) != -1) {
                        throw new AssertionError("binarySearch should return -1");
                    }
                    System.out.println("BinarySearch: 示例通过");
                }
            }
            '''
        ),
        "javascript": _code(
            '''
            /**
             * 在升序数组 nums 中查找 target，返回下标；不存在时返回 -1。
             * @param {number[]} nums
             * @param {number} target
             * @returns {number}
             */
            function binarySearch(nums, target) {
              let left = 0;
              let right = nums.length - 1;

              while (left <= right) {
                const mid = left + Math.floor((right - left) / 2);
                if (nums[mid] === target) {
                  return mid;
                }
                if (nums[mid] < target) {
                  left = mid + 1;
                } else {
                  right = mid - 1;
                }
              }
              return -1;
            }

            if (binarySearch([-1, 0, 3, 5, 9, 12], 9) !== 4) {
              throw new Error("binarySearch should return 4");
            }
            if (binarySearch([-1, 0, 3, 5, 9, 12], 2) !== -1) {
              throw new Error("binarySearch should return -1");
            }
            console.log("binarySearch: 示例通过");

            if (typeof module !== "undefined") {
              module.exports = { binarySearch };
            }
            '''
        ),
        "cpp": _code(
            '''
            #include <cassert>
            #include <iostream>
            #include <vector>

            int binarySearch(const std::vector<int>& nums, int target) {
                int left = 0;
                int right = static_cast<int>(nums.size()) - 1;
                while (left <= right) {
                    int mid = left + (right - left) / 2;
                    if (nums[mid] == target) {
                        return mid;
                    }
                    if (nums[mid] < target) {
                        left = mid + 1;
                    } else {
                        right = mid - 1;
                    }
                }
                return -1;
            }

            #ifndef KERYX_TEST
            int main() {
                assert(binarySearch({-1, 0, 3, 5, 9, 12}, 9) == 4);
                assert(binarySearch({-1, 0, 3, 5, 9, 12}, 2) == -1);
                std::cout << "binarySearch: 示例通过\\n";
                return 0;
            }
            #endif
            '''
        ),
    },
    "quick_sort": {
        "python": _code(
            '''
            def quick_sort(nums: list[int]) -> list[int]:
                """原地快速排序，并返回排序后的同一个列表，便于直接断言。"""
                def partition(left: int, right: int) -> int:
                    pivot = nums[right]
                    store = left
                    for index in range(left, right):
                        if nums[index] <= pivot:
                            nums[store], nums[index] = nums[index], nums[store]
                            store += 1
                    nums[store], nums[right] = nums[right], nums[store]
                    return store

                def sort(left: int, right: int) -> None:
                    if left >= right:
                        return
                    pivot_index = partition(left, right)
                    sort(left, pivot_index - 1)
                    sort(pivot_index + 1, right)

                sort(0, len(nums) - 1)
                return nums


            if __name__ == "__main__":
                assert quick_sort([3, 1, 2]) == [1, 2, 3]
                assert quick_sort([]) == []
                assert quick_sort([5, 5, 2, 1]) == [1, 2, 5, 5]
                print("quick_sort: 示例通过")
            '''
        ),
        "java": _code(
            '''
            import java.util.Arrays;

            public class QuickSort {
                private QuickSort() {
                }

                public static void quickSort(int[] nums) {
                    sort(nums, 0, nums.length - 1);
                }

                private static void sort(int[] nums, int left, int right) {
                    if (left >= right) {
                        return;
                    }
                    int pivotIndex = partition(nums, left, right);
                    sort(nums, left, pivotIndex - 1);
                    sort(nums, pivotIndex + 1, right);
                }

                private static int partition(int[] nums, int left, int right) {
                    int pivot = nums[right];
                    int store = left;
                    for (int index = left; index < right; index++) {
                        if (nums[index] <= pivot) {
                            int temp = nums[store];
                            nums[store] = nums[index];
                            nums[index] = temp;
                            store++;
                        }
                    }
                    int temp = nums[store];
                    nums[store] = nums[right];
                    nums[right] = temp;
                    return store;
                }

                public static void main(String[] args) {
                    int[] nums = {3, 1, 2};
                    quickSort(nums);
                    if (!Arrays.equals(nums, new int[]{1, 2, 3})) {
                        throw new AssertionError("quickSort failed");
                    }
                    System.out.println("QuickSort: 示例通过");
                }
            }
            '''
        ),
        "javascript": _code(
            '''
            function quickSort(nums) {
              function partition(left, right) {
                const pivot = nums[right];
                let store = left;
                for (let index = left; index < right; index += 1) {
                  if (nums[index] <= pivot) {
                    [nums[store], nums[index]] = [nums[index], nums[store]];
                    store += 1;
                  }
                }
                [nums[store], nums[right]] = [nums[right], nums[store]];
                return store;
              }

              function sort(left, right) {
                if (left >= right) {
                  return;
                }
                const pivotIndex = partition(left, right);
                sort(left, pivotIndex - 1);
                sort(pivotIndex + 1, right);
              }

              sort(0, nums.length - 1);
              return nums;
            }

            if (JSON.stringify(quickSort([3, 1, 2])) !== JSON.stringify([1, 2, 3])) {
              throw new Error("quickSort failed");
            }
            console.log("quickSort: 示例通过");

            if (typeof module !== "undefined") {
              module.exports = { quickSort };
            }
            '''
        ),
        "cpp": _code(
            '''
            #include <algorithm>
            #include <cassert>
            #include <iostream>
            #include <vector>

            static int partition(std::vector<int>& nums, int left, int right) {
                int pivot = nums[right];
                int store = left;
                for (int index = left; index < right; ++index) {
                    if (nums[index] <= pivot) {
                        std::swap(nums[store], nums[index]);
                        ++store;
                    }
                }
                std::swap(nums[store], nums[right]);
                return store;
            }

            static void sortRange(std::vector<int>& nums, int left, int right) {
                if (left >= right) {
                    return;
                }
                int pivotIndex = partition(nums, left, right);
                sortRange(nums, left, pivotIndex - 1);
                sortRange(nums, pivotIndex + 1, right);
            }

            void quickSort(std::vector<int>& nums) {
                sortRange(nums, 0, static_cast<int>(nums.size()) - 1);
            }

            #ifndef KERYX_TEST
            int main() {
                std::vector<int> nums{3, 1, 2};
                quickSort(nums);
                assert((nums == std::vector<int>{1, 2, 3}));
                std::cout << "quickSort: 示例通过\\n";
                return 0;
            }
            #endif
            '''
        ),
    },
    "fibonacci": {
        "python": _code(
            '''
            def fibonacci(n: int) -> int:
                """返回第 n 个斐波那契数，F(0)=0、F(1)=1。"""
                if isinstance(n, bool) or not isinstance(n, int):
                    raise TypeError("n must be an integer")
                if n < 0:
                    raise ValueError("n must be non-negative")

                previous, current = 0, 1
                for _ in range(n):
                    previous, current = current, previous + current
                return previous


            if __name__ == "__main__":
                assert fibonacci(0) == 0
                assert fibonacci(1) == 1
                assert fibonacci(10) == 55
                print("fibonacci: 示例通过")
            '''
        ),
        "java": _code(
            '''
            import java.math.BigInteger;

            public class Fibonacci {
                private Fibonacci() {
                }

                public static BigInteger fibonacci(int n) {
                    if (n < 0) {
                        throw new IllegalArgumentException("n must be non-negative");
                    }
                    BigInteger previous = BigInteger.ZERO;
                    BigInteger current = BigInteger.ONE;
                    for (int index = 0; index < n; index++) {
                        BigInteger next = previous.add(current);
                        previous = current;
                        current = next;
                    }
                    return previous;
                }

                public static void main(String[] args) {
                    if (!fibonacci(10).equals(BigInteger.valueOf(55))) {
                        throw new AssertionError("fibonacci(10) should be 55");
                    }
                    System.out.println("Fibonacci: 示例通过");
                }
            }
            '''
        ),
        "javascript": _code(
            '''
            function fibonacci(n) {
              if (!Number.isInteger(n)) {
                throw new TypeError("n must be an integer");
              }
              if (n < 0) {
                throw new RangeError("n must be non-negative");
              }

              let previous = 0n;
              let current = 1n;
              for (let index = 0; index < n; index += 1) {
                [previous, current] = [current, previous + current];
              }
              return previous;
            }

            if (fibonacci(10) !== 55n) {
              throw new Error("fibonacci(10) should be 55n");
            }
            console.log("fibonacci: 示例通过");

            if (typeof module !== "undefined") {
              module.exports = { fibonacci };
            }
            '''
        ),
        "cpp": _code(
            '''
            #include <cassert>
            #include <iostream>
            #include <stdexcept>

            unsigned long long fibonacci(int n) {
                if (n < 0) {
                    throw std::invalid_argument("n must be non-negative");
                }
                unsigned long long previous = 0;
                unsigned long long current = 1;
                for (int index = 0; index < n; ++index) {
                    unsigned long long next = previous + current;
                    previous = current;
                    current = next;
                }
                return previous;
            }

            #ifndef KERYX_TEST
            int main() {
                assert(fibonacci(0) == 0);
                assert(fibonacci(10) == 55);
                std::cout << "fibonacci: 示例通过\\n";
                return 0;
            }
            #endif
            '''
        ),
    },
    "palindrome": {
        "python": _code(
            '''
            def is_palindrome(text: str) -> bool:
                """忽略大小写和非字母数字字符，判断文本是否为回文。"""
                if not isinstance(text, str):
                    raise TypeError("text must be a string")

                left, right = 0, len(text) - 1
                while left < right:
                    while left < right and not text[left].isalnum():
                        left += 1
                    while left < right and not text[right].isalnum():
                        right -= 1
                    if text[left].lower() != text[right].lower():
                        return False
                    left += 1
                    right -= 1
                return True


            if __name__ == "__main__":
                assert is_palindrome("A man, a plan, a canal: Panama")
                assert not is_palindrome("race a car")
                assert is_palindrome("")
                print("is_palindrome: 示例通过")
            '''
        ),
        "java": _code(
            '''
            public class Palindrome {
                private Palindrome() {
                }

                public static boolean isPalindrome(String text) {
                    if (text == null) {
                        throw new IllegalArgumentException("text must not be null");
                    }
                    int left = 0;
                    int right = text.length() - 1;
                    while (left < right) {
                        while (left < right && !Character.isLetterOrDigit(text.charAt(left))) {
                            left++;
                        }
                        while (left < right && !Character.isLetterOrDigit(text.charAt(right))) {
                            right--;
                        }
                        if (Character.toLowerCase(text.charAt(left))
                                != Character.toLowerCase(text.charAt(right))) {
                            return false;
                        }
                        left++;
                        right--;
                    }
                    return true;
                }

                public static void main(String[] args) {
                    if (!isPalindrome("A man, a plan, a canal: Panama")) {
                        throw new AssertionError("expected a palindrome");
                    }
                    if (isPalindrome("race a car")) {
                        throw new AssertionError("expected not a palindrome");
                    }
                    System.out.println("Palindrome: 示例通过");
                }
            }
            '''
        ),
        "javascript": _code(
            '''
            /**
             * 忽略大小写和非字母数字字符，判断文本是否为回文。
             * 注意：此示例按 ASCII 字母数字处理。
             */
            function isPalindrome(text) {
              if (typeof text !== "string") {
                throw new TypeError("text must be a string");
              }

              let left = 0;
              let right = text.length - 1;
              const isAlphaNumeric = (character) => /[a-z0-9]/i.test(character);

              while (left < right) {
                while (left < right && !isAlphaNumeric(text[left])) {
                  left += 1;
                }
                while (left < right && !isAlphaNumeric(text[right])) {
                  right -= 1;
                }
                if (text[left].toLowerCase() !== text[right].toLowerCase()) {
                  return false;
                }
                left += 1;
                right -= 1;
              }
              return true;
            }

            if (!isPalindrome("A man, a plan, a canal: Panama")) {
              throw new Error("expected a palindrome");
            }
            if (isPalindrome("race a car")) {
              throw new Error("expected not a palindrome");
            }
            console.log("isPalindrome: 示例通过");

            if (typeof module !== "undefined") {
              module.exports = { isPalindrome };
            }
            '''
        ),
        "cpp": _code(
            '''
            #include <cctype>
            #include <cassert>
            #include <iostream>
            #include <string>

            bool isPalindrome(const std::string& text) {
                int left = 0;
                int right = static_cast<int>(text.size()) - 1;
                while (left < right) {
                    while (left < right &&
                           !std::isalnum(static_cast<unsigned char>(text[left]))) {
                        ++left;
                    }
                    while (left < right &&
                           !std::isalnum(static_cast<unsigned char>(text[right]))) {
                        --right;
                    }
                    if (std::tolower(static_cast<unsigned char>(text[left])) !=
                        std::tolower(static_cast<unsigned char>(text[right]))) {
                        return false;
                    }
                    ++left;
                    --right;
                }
                return true;
            }

            #ifndef KERYX_TEST
            int main() {
                assert(isPalindrome("A man, a plan, a canal: Panama"));
                assert(!isPalindrome("race a car"));
                std::cout << "isPalindrome: 示例通过\\n";
                return 0;
            }
            #endif
            '''
        ),
    },
    "two_sum": {
        "python": _code(
            '''
            def two_sum(nums: list[int], target: int) -> list[int]:
                """返回和为 target 的两个下标；不存在时返回空列表。"""
                seen: dict[int, int] = {}
                for index, value in enumerate(nums):
                    needed = target - value
                    if needed in seen:
                        return [seen[needed], index]
                    seen[value] = index
                return []


            if __name__ == "__main__":
                assert two_sum([2, 7, 11, 15], 9) == [0, 1]
                assert two_sum([3, 2, 4], 6) == [1, 2]
                assert two_sum([3, 3], 6) == [0, 1]
                assert two_sum([], 0) == []
                print("two_sum: 示例通过")
            '''
        ),
        "java": _code(
            '''
            import java.util.Arrays;
            import java.util.HashMap;
            import java.util.Map;

            public class TwoSum {
                private TwoSum() {
                }

                public static int[] twoSum(int[] nums, int target) {
                    Map<Integer, Integer> seen = new HashMap<>();
                    for (int index = 0; index < nums.length; index++) {
                        int needed = target - nums[index];
                        if (seen.containsKey(needed)) {
                            return new int[]{seen.get(needed), index};
                        }
                        seen.put(nums[index], index);
                    }
                    return new int[]{};
                }

                public static void main(String[] args) {
                    int[] result = twoSum(new int[]{2, 7, 11, 15}, 9);
                    if (!Arrays.equals(result, new int[]{0, 1})) {
                        throw new AssertionError("twoSum failed");
                    }
                    System.out.println("TwoSum: 示例通过");
                }
            }
            '''
        ),
        "javascript": _code(
            '''
            function twoSum(nums, target) {
              const seen = new Map();
              for (let index = 0; index < nums.length; index += 1) {
                const needed = target - nums[index];
                if (seen.has(needed)) {
                  return [seen.get(needed), index];
                }
                seen.set(nums[index], index);
              }
              return [];
            }

            if (JSON.stringify(twoSum([2, 7, 11, 15], 9)) !== JSON.stringify([0, 1])) {
              throw new Error("twoSum failed");
            }
            console.log("twoSum: 示例通过");

            if (typeof module !== "undefined") {
              module.exports = { twoSum };
            }
            '''
        ),
        "cpp": _code(
            '''
            #include <cassert>
            #include <iostream>
            #include <unordered_map>
            #include <vector>

            std::vector<int> twoSum(const std::vector<int>& nums, int target) {
                std::unordered_map<int, int> seen;
                for (int index = 0; index < static_cast<int>(nums.size()); ++index) {
                    int needed = target - nums[index];
                    auto found = seen.find(needed);
                    if (found != seen.end()) {
                        return {found->second, index};
                    }
                    seen.emplace(nums[index], index);
                }
                return {};
            }

            #ifndef KERYX_TEST
            int main() {
                assert((twoSum({2, 7, 11, 15}, 9) == std::vector<int>{0, 1}));
                assert((twoSum({3, 2, 4}, 6) == std::vector<int>{1, 2}));
                std::cout << "twoSum: 示例通过\\n";
                return 0;
            }
            #endif
            '''
        ),
    },
    "lru_cache": {
        "python": _code(
            '''
            from collections import OrderedDict


            class LRUCache:
                """容量有限的最近最少使用缓存。"""

                def __init__(self, capacity: int):
                    if capacity <= 0:
                        raise ValueError("capacity must be positive")
                    self.capacity = capacity
                    self._items: OrderedDict[int, int] = OrderedDict()

                def get(self, key: int) -> int:
                    if key not in self._items:
                        return -1
                    self._items.move_to_end(key)
                    return self._items[key]

                def put(self, key: int, value: int) -> None:
                    if key in self._items:
                        self._items.move_to_end(key)
                        self._items[key] = value
                        return
                    self._items[key] = value
                    if len(self._items) > self.capacity:
                        self._items.popitem(last=False)


            if __name__ == "__main__":
                cache = LRUCache(2)
                cache.put(1, 1)
                cache.put(2, 2)
                assert cache.get(1) == 1
                cache.put(3, 3)
                assert cache.get(2) == -1
                assert cache.get(3) == 3
                print("LRUCache: 示例通过")
            '''
        ),
        "java": _code(
            '''
            import java.util.Iterator;
            import java.util.LinkedHashMap;
            import java.util.Map;

            public class LRUCache {
                private final int capacity;
                private final LinkedHashMap<Integer, Integer> items;

                public LRUCache(int capacity) {
                    if (capacity <= 0) {
                        throw new IllegalArgumentException("capacity must be positive");
                    }
                    this.capacity = capacity;
                    this.items = new LinkedHashMap<>(16, 0.75f, true);
                }

                public int get(int key) {
                    Integer value = items.get(key);
                    return value == null ? -1 : value;
                }

                public void put(int key, int value) {
                    if (items.containsKey(key)) {
                        items.put(key, value);
                        return;
                    }
                    if (items.size() >= capacity) {
                        Iterator<Map.Entry<Integer, Integer>> iterator =
                                items.entrySet().iterator();
                        if (iterator.hasNext()) {
                            iterator.next();
                            iterator.remove();
                        }
                    }
                    items.put(key, value);
                }

                public static void main(String[] args) {
                    LRUCache cache = new LRUCache(2);
                    cache.put(1, 1);
                    cache.put(2, 2);
                    if (cache.get(1) != 1) {
                        throw new AssertionError("get(1) should return 1");
                    }
                    cache.put(3, 3);
                    if (cache.get(2) != -1) {
                        throw new AssertionError("get(2) should return -1");
                    }
                    if (cache.get(3) != 3) {
                        throw new AssertionError("get(3) should return 3");
                    }
                    System.out.println("LRUCache: 示例通过");
                }
            }
            '''
        ),
        "javascript": _code(
            '''
            class LRUCache {
              constructor(capacity) {
                if (!Number.isInteger(capacity) || capacity <= 0) {
                  throw new RangeError("capacity must be a positive integer");
                }
                this.capacity = capacity;
                this.items = new Map();
              }

              get(key) {
                if (!this.items.has(key)) {
                  return -1;
                }
                const value = this.items.get(key);
                this.items.delete(key);
                this.items.set(key, value);
                return value;
              }

              put(key, value) {
                if (this.items.has(key)) {
                  this.items.delete(key);
                  this.items.set(key, value);
                  return;
                }
                this.items.set(key, value);
                if (this.items.size > this.capacity) {
                  const oldestKey = this.items.keys().next().value;
                  this.items.delete(oldestKey);
                }
              }
            }

            const cache = new LRUCache(2);
            cache.put(1, 1);
            cache.put(2, 2);
            if (cache.get(1) !== 1) {
              throw new Error("get(1) should return 1");
            }
            cache.put(3, 3);
            if (cache.get(2) !== -1) {
              throw new Error("get(2) should return -1");
            }
            console.log("LRUCache: 示例通过");

            if (typeof module !== "undefined") {
              module.exports = { LRUCache };
            }
            '''
        ),
        "cpp": _code(
            '''
            #include <cassert>
            #include <iostream>
            #include <iterator>
            #include <list>
            #include <stdexcept>
            #include <unordered_map>
            #include <utility>

            class LRUCache {
            public:
                explicit LRUCache(int capacity) : capacity_(capacity) {
                    if (capacity <= 0) {
                        throw std::invalid_argument("capacity must be positive");
                    }
                }

                int get(int key) {
                    auto found = index_.find(key);
                    if (found == index_.end()) {
                        return -1;
                    }
                    order_.splice(order_.begin(), order_, found->second);
                    return found->second->second;
                }

                void put(int key, int value) {
                    auto found = index_.find(key);
                    if (found != index_.end()) {
                        found->second->second = value;
                        order_.splice(order_.begin(), order_, found->second);
                        return;
                    }
                    if (static_cast<int>(order_.size()) == capacity_) {
                        auto last = std::prev(order_.end());
                        index_.erase(last->first);
                        order_.pop_back();
                    }
                    order_.emplace_front(key, value);
                    index_[key] = order_.begin();
                }

            private:
                int capacity_;
                std::list<std::pair<int, int>> order_;
                std::unordered_map<int, std::list<std::pair<int, int>>::iterator> index_;
            };

            #ifndef KERYX_TEST
            int main() {
                LRUCache cache(2);
                cache.put(1, 1);
                cache.put(2, 2);
                assert(cache.get(1) == 1);
                cache.put(3, 3);
                assert(cache.get(2) == -1);
                assert(cache.get(3) == 3);
                std::cout << "LRUCache: 示例通过\\n";
                return 0;
            }
            #endif
            '''
        ),
    },
}


GENERIC_TEMPLATES: dict[str, str] = {
    "python": _code(
        '''
        # 需求：__PROMPT__
        # 这是离线演示模式生成的骨架；接入大模型后会生成完整实现。


        def solve(*args, **kwargs):
            """根据需求实现核心逻辑，并按约定返回结果。"""
            # TODO: 1. 校验参数类型和边界
            # TODO: 2. 实现核心逻辑
            # TODO: 3. 返回结果或抛出明确异常
            raise NotImplementedError("请补充实现，或配置大模型后重新生成")


        if __name__ == "__main__":
            print("请先实现 solve 函数")
        '''
    ),
    "java": _code(
        '''
        public class Solution {
            // 需求：__PROMPT__
            // 这是离线演示模式生成的骨架；接入大模型后会生成完整实现。

            public static Object solve(Object... args) {
                // TODO: 1. 校验参数类型和边界
                // TODO: 2. 实现核心逻辑
                // TODO: 3. 返回结果或抛出明确异常
                throw new UnsupportedOperationException("请补充实现，或配置大模型后重新生成");
            }

            public static void main(String[] args) {
                System.out.println("请先实现 solve 函数");
            }
        }
        '''
    ),
    "javascript": _code(
        '''
        // 需求：__PROMPT__
        // 这是离线演示模式生成的骨架；接入大模型后会生成完整实现。

        function solve(...args) {
          // TODO: 1. 校验参数类型和边界
          // TODO: 2. 实现核心逻辑
          // TODO: 3. 返回结果或抛出明确异常
          throw new Error("请补充实现，或配置大模型后重新生成");
        }

        if (typeof module !== "undefined") {
          module.exports = { solve };
        }
        '''
    ),
    "cpp": _code(
        '''
        // 需求：__PROMPT__
        // 这是离线演示模式生成的骨架；请根据实际需求修改函数签名。
        #include <iostream>
        #include <stdexcept>
        #include <vector>

        std::vector<int> solve(const std::vector<int>& input) {
            // TODO: 1. 校验参数类型和边界
            // TODO: 2. 实现核心逻辑
            // TODO: 3. 返回结果或抛出明确异常
            (void)input;
            throw std::runtime_error("请补充实现，或配置大模型后重新生成");
        }

        #ifndef KERYX_TEST
        int main() {
            std::cout << "请先实现 solve 函数\\n";
            return 0;
        }
        #endif
        '''
    ),    "verilog": _code(
        '''
        // 需求：__PROMPT__
        // 离线演示骨架：请根据目标器件、时钟和复位补全实现。
        module keryx_demo (
            input  wire clk,
            input  wire rst_n
        );
            // TODO: 补充端口、寄存器/线网和核心逻辑
        endmodule
        '''
    ),
}


def find_template(task: str, language: str) -> str:
    return TEMPLATES[task][language]


# Remove accidental empty entries from the notes dictionaries above.
for _task_info in TASK_INFO.values():
    _task_info["notes"] = {
        key: value for key, value in _task_info["notes"].items() if value
    }
