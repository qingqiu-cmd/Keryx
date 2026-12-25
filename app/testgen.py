"""Deterministic unit-test generation for the offline demo.

For six well-known tasks we ship hand-written tests in four languages. For
arbitrary code the offline mode only creates a test scaffold: it does not
pretend to infer business semantics. LLM mode is the real path for that.
"""

from __future__ import annotations

import ast
import re
import textwrap

from .offline import detect_task

def _code(text: str) -> str:
    return textwrap.dedent(text).strip()


FRAMEWORKS = {
    "python": "pytest",
    "java": "JUnit 5",
    "javascript": "Jest",
    "cpp": "C++ assert（零依赖）",
    "verilog": "自检测试平台（self-checking testbench）；Xilinx 项目用 xsim，通用环境可用 iverilog + vvp",
}

TASK_MARKERS = {
    "binary_search": {
        "python": "binary_search",
        "java": "BinarySearch",
        "javascript": "binarySearch",
        "cpp": "binarySearch",
    },
    "quick_sort": {
        "python": "quick_sort",
        "java": "QuickSort",
        "javascript": "quickSort",
        "cpp": "quickSort",
    },
    "fibonacci": {
        "python": "fibonacci",
        "java": "Fibonacci",
        "javascript": "fibonacci",
        "cpp": "fibonacci",
    },
    "palindrome": {
        "python": "is_palindrome",
        "java": "Palindrome",
        "javascript": "isPalindrome",
        "cpp": "isPalindrome",
    },
    "two_sum": {
        "python": "two_sum",
        "java": "TwoSum",
        "javascript": "twoSum",
        "cpp": "twoSum",
    },
    "lru_cache": {
        "python": "LRUCache",
        "java": "LRUCache",
        "javascript": "LRUCache",
        "cpp": "LRUCache",
    },
}

TASK_CASES = {
    "binary_search": ["目标存在", "目标不存在", "空数组", "单元素"],
    "quick_sort": ["普通数组", "空数组", "重复元素"],
    "fibonacci": ["F(0)", "F(10)", "负数抛异常"],
    "palindrome": ["含标点回文", "非回文", "空字符串"],
    "two_sum": ["存在解", "重复元素", "不存在解"],
    "lru_cache": ["淘汰最久未使用", "更新已有键", "容量边界"],
}

KNOWN_TESTS: dict[str, dict[str, str]] = {
    "binary_search": {
        "python": _code(
            '''
            import pytest
            from solution import binary_search


            @pytest.mark.parametrize(
                "nums,target,expected",
                [
                    ([-1, 0, 3, 5, 9, 12], 9, 4),
                    ([-1, 0, 3, 5, 9, 12], 2, -1),
                    ([], 1, -1),
                    ([5], 5, 0),
                ],
            )
            def test_binary_search(nums, target, expected):
                assert binary_search(nums, target) == expected
            '''
        ),
        "javascript": _code(
            '''
            const { binarySearch } = require("./solution");

            describe("binarySearch", () => {
              test("returns the index of an existing target", () => {
                expect(binarySearch([-1, 0, 3, 5, 9, 12], 9)).toBe(4);
              });

              test("returns -1 when the target is missing", () => {
                expect(binarySearch([-1, 0, 3, 5, 9, 12], 2)).toBe(-1);
              });

              test("handles an empty array and a single element", () => {
                expect(binarySearch([], 1)).toBe(-1);
                expect(binarySearch([5], 5)).toBe(0);
              });
            });
            '''
        ),
        "java": _code(
            '''
            import org.junit.jupiter.api.Test;
            import static org.junit.jupiter.api.Assertions.assertEquals;

            class BinarySearchTest {
                @Test
                void findsExistingTarget() {
                    int[] nums = {-1, 0, 3, 5, 9, 12};
                    assertEquals(4, BinarySearch.binarySearch(nums, 9));
                }

                @Test
                void returnsMinusOneWhenMissing() {
                    int[] nums = {-1, 0, 3, 5, 9, 12};
                    assertEquals(-1, BinarySearch.binarySearch(nums, 2));
                }

                @Test
                void handlesEmptyAndSingleElement() {
                    assertEquals(-1, BinarySearch.binarySearch(new int[]{}, 1));
                    assertEquals(0, BinarySearch.binarySearch(new int[]{5}, 5));
                }
            }
            '''
        ),
        "cpp": _code(
            '''
            #ifndef KERYX_TEST
            #define KERYX_TEST
            #endif

            #include <cassert>
            #include <iostream>
            #include <vector>
            #include "solution.cpp"

            int main() {
                assert(binarySearch({-1, 0, 3, 5, 9, 12}, 9) == 4);
                assert(binarySearch({-1, 0, 3, 5, 9, 12}, 2) == -1);
                assert(binarySearch({}, 1) == -1);
                assert(binarySearch({5}, 5) == 0);
                std::cout << "all tests passed\\n";
                return 0;
            }
            '''
        ),
    },
    "quick_sort": {
        "python": _code(
            '''
            import pytest
            from solution import quick_sort


            @pytest.mark.parametrize(
                "nums,expected",
                [
                    ([3, 1, 2], [1, 2, 3]),
                    ([], []),
                    ([5, 5, 2, 1], [1, 2, 5, 5]),
                ],
            )
            def test_quick_sort(nums, expected):
                assert quick_sort(nums) == expected
            '''
        ),
        "javascript": _code(
            '''
            const { quickSort } = require("./solution");

            describe("quickSort", () => {
              test("sorts a normal array", () => {
                expect(quickSort([3, 1, 2])).toEqual([1, 2, 3]);
              });

              test("handles an empty array", () => {
                expect(quickSort([])).toEqual([]);
              });

              test("keeps duplicate values", () => {
                expect(quickSort([5, 5, 2, 1])).toEqual([1, 2, 5, 5]);
              });
            });
            '''
        ),
        "java": _code(
            '''
            import org.junit.jupiter.api.Test;
            import static org.junit.jupiter.api.Assertions.assertArrayEquals;

            class QuickSortTest {
                @Test
                void sortsNormalArray() {
                    int[] nums = {3, 1, 2};
                    QuickSort.quickSort(nums);
                    assertArrayEquals(new int[]{1, 2, 3}, nums);
                }

                @Test
                void handlesDuplicates() {
                    int[] nums = {5, 5, 2, 1};
                    QuickSort.quickSort(nums);
                    assertArrayEquals(new int[]{1, 2, 5, 5}, nums);
                }
            }
            '''
        ),
        "cpp": _code(
            '''
            #ifndef KERYX_TEST
            #define KERYX_TEST
            #endif

            #include <cassert>
            #include <iostream>
            #include <vector>
            #include "solution.cpp"

            int main() {
                std::vector<int> normal{3, 1, 2};
                quickSort(normal);
                assert((normal == std::vector<int>{1, 2, 3}));

                std::vector<int> duplicates{5, 5, 2, 1};
                quickSort(duplicates);
                assert((duplicates == std::vector<int>{1, 2, 5, 5}));

                std::cout << "all tests passed\\n";
                return 0;
            }
            '''
        ),
    },
    "fibonacci": {
        "python": _code(
            '''
            import pytest
            from solution import fibonacci


            @pytest.mark.parametrize("n,expected", [(0, 0), (1, 1), (10, 55)])
            def test_fibonacci(n, expected):
                assert fibonacci(n) == expected


            def test_fibonacci_rejects_negative():
                with pytest.raises(ValueError):
                    fibonacci(-1)


            def test_fibonacci_rejects_non_integer():
                with pytest.raises(TypeError):
                    fibonacci(1.5)
            '''
        ),
        "javascript": _code(
            '''
            const { fibonacci } = require("./solution");

            describe("fibonacci", () => {
              test("computes known values", () => {
                expect(fibonacci(0)).toBe(0n);
                expect(fibonacci(1)).toBe(1n);
                expect(fibonacci(10)).toBe(55n);
              });

              test("rejects negative and non-integer input", () => {
                expect(() => fibonacci(-1)).toThrow(RangeError);
                expect(() => fibonacci(1.5)).toThrow(TypeError);
              });
            });
            '''
        ),
        "java": _code(
            '''
            import java.math.BigInteger;
            import org.junit.jupiter.api.Test;
            import static org.junit.jupiter.api.Assertions.assertEquals;
            import static org.junit.jupiter.api.Assertions.assertThrows;

            class FibonacciTest {
                @Test
                void computesKnownValues() {
                    assertEquals(BigInteger.ZERO, Fibonacci.fibonacci(0));
                    assertEquals(BigInteger.ONE, Fibonacci.fibonacci(1));
                    assertEquals(BigInteger.valueOf(55), Fibonacci.fibonacci(10));
                }

                @Test
                void rejectsNegativeInput() {
                    assertThrows(IllegalArgumentException.class, () -> Fibonacci.fibonacci(-1));
                }
            }
            '''
        ),
        "cpp": _code(
            '''
            #ifndef KERYX_TEST
            #define KERYX_TEST
            #endif

            #include <cassert>
            #include <iostream>
            #include <stdexcept>
            #include "solution.cpp"

            int main() {
                assert(fibonacci(0) == 0);
                assert(fibonacci(1) == 1);
                assert(fibonacci(10) == 55);

                bool threw = false;
                try {
                    fibonacci(-1);
                } catch (const std::invalid_argument&) {
                    threw = true;
                }
                assert(threw);

                std::cout << "all tests passed\\n";
                return 0;
            }
            '''
        ),
    },
    "palindrome": {
        "python": _code(
            '''
            from solution import is_palindrome


            def test_palindrome_ignores_case_and_punctuation():
                assert is_palindrome("A man, a plan, a canal: Panama")


            def test_non_palindrome():
                assert not is_palindrome("race a car")


            def test_empty_string_is_palindrome():
                assert is_palindrome("")
            '''
        ),
        "javascript": _code(
            '''
            const { isPalindrome } = require("./solution");

            describe("isPalindrome", () => {
              test("ignores case and punctuation", () => {
                expect(isPalindrome("A man, a plan, a canal: Panama")).toBe(true);
              });

              test("rejects a non-palindrome", () => {
                expect(isPalindrome("race a car")).toBe(false);
              });

              test("treats the empty string as a palindrome", () => {
                expect(isPalindrome("")).toBe(true);
              });
            });
            '''
        ),
        "java": _code(
            '''
            import org.junit.jupiter.api.Test;
            import static org.junit.jupiter.api.Assertions.assertFalse;
            import static org.junit.jupiter.api.Assertions.assertThrows;
            import static org.junit.jupiter.api.Assertions.assertTrue;

            class PalindromeTest {
                @Test
                void ignoresCaseAndPunctuation() {
                    assertTrue(Palindrome.isPalindrome("A man, a plan, a canal: Panama"));
                }

                @Test
                void rejectsNonPalindrome() {
                    assertFalse(Palindrome.isPalindrome("race a car"));
                }

                @Test
                void handlesEmptyAndNull() {
                    assertTrue(Palindrome.isPalindrome(""));
                    assertThrows(IllegalArgumentException.class, () -> Palindrome.isPalindrome(null));
                }
            }
            '''
        ),
        "cpp": _code(
            '''
            #ifndef KERYX_TEST
            #define KERYX_TEST
            #endif

            #include <cassert>
            #include <iostream>
            #include "solution.cpp"

            int main() {
                assert(isPalindrome("A man, a plan, a canal: Panama"));
                assert(!isPalindrome("race a car"));
                assert(isPalindrome(""));
                std::cout << "all tests passed\\n";
                return 0;
            }
            '''
        ),
    },
    "two_sum": {
        "python": _code(
            '''
            import pytest
            from solution import two_sum


            @pytest.mark.parametrize(
                "nums,target,expected",
                [
                    ([2, 7, 11, 15], 9, [0, 1]),
                    ([3, 2, 4], 6, [1, 2]),
                    ([3, 3], 6, [0, 1]),
                    ([], 0, []),
                ],
            )
            def test_two_sum(nums, target, expected):
                assert two_sum(nums, target) == expected
            '''
        ),
        "javascript": _code(
            '''
            const { twoSum } = require("./solution");

            describe("twoSum", () => {
              test("finds a normal pair", () => {
                expect(twoSum([2, 7, 11, 15], 9)).toEqual([0, 1]);
              });

              test("handles duplicates", () => {
                expect(twoSum([3, 3], 6)).toEqual([0, 1]);
              });

              test("returns an empty array when no pair exists", () => {
                expect(twoSum([], 0)).toEqual([]);
              });
            });
            '''
        ),
        "java": _code(
            '''
            import org.junit.jupiter.api.Test;
            import static org.junit.jupiter.api.Assertions.assertArrayEquals;

            class TwoSumTest {
                @Test
                void findsPair() {
                    assertArrayEquals(new int[]{0, 1}, TwoSum.twoSum(new int[]{2, 7, 11, 15}, 9));
                }

                @Test
                void handlesDuplicates() {
                    assertArrayEquals(new int[]{0, 1}, TwoSum.twoSum(new int[]{3, 3}, 6));
                }

                @Test
                void returnsEmptyArrayWhenNoPairExists() {
                    assertArrayEquals(new int[]{}, TwoSum.twoSum(new int[]{}, 0));
                }
            }
            '''
        ),
        "cpp": _code(
            '''
            #ifndef KERYX_TEST
            #define KERYX_TEST
            #endif

            #include <cassert>
            #include <iostream>
            #include <vector>
            #include "solution.cpp"

            int main() {
                assert((twoSum({2, 7, 11, 15}, 9) == std::vector<int>{0, 1}));
                assert((twoSum({3, 3}, 6) == std::vector<int>{0, 1}));
                assert((twoSum({}, 0) == std::vector<int>{}));
                std::cout << "all tests passed\\n";
                return 0;
            }
            '''
        ),
    },
    "lru_cache": {
        "python": _code(
            '''
            import pytest
            from solution import LRUCache


            def test_lru_evicts_least_recently_used():
                cache = LRUCache(2)
                cache.put(1, 1)
                cache.put(2, 2)
                assert cache.get(1) == 1
                cache.put(3, 3)
                assert cache.get(2) == -1
                assert cache.get(3) == 3


            def test_updating_existing_key_refreshes_recency():
                cache = LRUCache(2)
                cache.put(1, 1)
                cache.put(2, 2)
                cache.put(1, 10)
                cache.put(3, 3)
                assert cache.get(2) == -1
                assert cache.get(1) == 10


            def test_capacity_must_be_positive():
                with pytest.raises(ValueError):
                    LRUCache(0)
            '''
        ),
        "javascript": _code(
            '''
            const { LRUCache } = require("./solution");

            describe("LRUCache", () => {
              test("evicts the least recently used entry", () => {
                const cache = new LRUCache(2);
                cache.put(1, 1);
                cache.put(2, 2);
                expect(cache.get(1)).toBe(1);
                cache.put(3, 3);
                expect(cache.get(2)).toBe(-1);
                expect(cache.get(3)).toBe(3);
              });

              test("updating an existing key refreshes recency", () => {
                const cache = new LRUCache(2);
                cache.put(1, 1);
                cache.put(2, 2);
                cache.put(1, 10);
                cache.put(3, 3);
                expect(cache.get(2)).toBe(-1);
                expect(cache.get(1)).toBe(10);
              });

              test("rejects a non-positive capacity", () => {
                expect(() => new LRUCache(0)).toThrow(RangeError);
              });
            });
            '''
        ),
        "java": _code(
            '''
            import org.junit.jupiter.api.Test;
            import static org.junit.jupiter.api.Assertions.assertEquals;
            import static org.junit.jupiter.api.Assertions.assertThrows;

            class LRUCacheTest {
                @Test
                void evictsLeastRecentlyUsed() {
                    LRUCache cache = new LRUCache(2);
                    cache.put(1, 1);
                    cache.put(2, 2);
                    assertEquals(1, cache.get(1));
                    cache.put(3, 3);
                    assertEquals(-1, cache.get(2));
                    assertEquals(3, cache.get(3));
                }

                @Test
                void updatingExistingKeyRefreshesRecency() {
                    LRUCache cache = new LRUCache(2);
                    cache.put(1, 1);
                    cache.put(2, 2);
                    cache.put(1, 10);
                    cache.put(3, 3);
                    assertEquals(-1, cache.get(2));
                    assertEquals(10, cache.get(1));
                }

                @Test
                void rejectsNonPositiveCapacity() {
                    assertThrows(IllegalArgumentException.class, () -> new LRUCache(0));
                }
            }
            '''
        ),
        "cpp": _code(
            '''
            #ifndef KERYX_TEST
            #define KERYX_TEST
            #endif

            #include <cassert>
            #include <iostream>
            #include <stdexcept>
            #include "solution.cpp"

            int main() {
                LRUCache cache(2);
                cache.put(1, 1);
                cache.put(2, 2);
                assert(cache.get(1) == 1);
                cache.put(3, 3);
                assert(cache.get(2) == -1);
                assert(cache.get(3) == 3);

                bool threw = false;
                try {
                    LRUCache invalid(0);
                } catch (const std::invalid_argument&) {
                    threw = true;
                }
                assert(threw);

                std::cout << "all tests passed\\n";
                return 0;
            }
            '''
        ),
    },
}


def _python_generic(code: str) -> str:
    functions: list[str] = []
    try:
        tree = ast.parse(code)
    except SyntaxError:
        tree = None
    if tree is not None:
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if not node.name.startswith("_") and node.name not in functions:
                    functions.append(node.name)

    if not functions:
        return _code(
            '''
            import pytest

            # TODO: 将 solution 替换为你的真实模块名。
            @pytest.mark.skip(reason="TODO: 补充被测函数、输入和断言")
            def test_placeholder():
                assert True
            '''
        )

    imports = ", ".join(functions[:8])
    body = "\n\n".join(
        f'''@pytest.mark.skip(reason="TODO: 补充输入、调用和断言")
def test_{name}_normal_case():
    result = {name}(...)
    assert result is not None'''
        for name in functions[:8]
    )
    return (
        "import pytest\n"
        f"from solution import {imports}\n\n\n"
        + body
        + "\n"
    )


def _javascript_generic(code: str) -> str:
    names = re.findall(
        r"(?:function\s+([A-Za-z_$][\w$]*)|class\s+([A-Za-z_$][\w$]*))",
        code,
    )
    functions = [name or cls for name, cls in names][:8] or ["solve"]
    imports = ", ".join(functions)
    tests = "\n".join(
        f'''  test.todo("正常输入（{name}）");
  test.todo("边界输入（{name}）");
  test.todo("非法输入（{name}）");'''
        for name in functions
    )
    return _code(
        f'''
        // TODO: 将函数/类名替换为实际导出，并确保 solution.js 中有 module.exports。
        const {{ {imports} }} = require("./solution");

        describe("{functions[0]}", () => {{
        {tests}
        }});
        '''
    )


def _java_generic(code: str) -> str:
    class_match = re.search(r"public\s+class\s+([A-Za-z_]\w*)", code)
    class_name = class_match.group(1) if class_match else "Solution"
    return _code(
        f'''
        import org.junit.jupiter.api.Disabled;
        import org.junit.jupiter.api.Test;

        class {class_name}Test {{
            @Test
            @Disabled("TODO: 补充被测方法、输入与断言")
            void placeholder() {{
            }}
        }}
        '''
    )


def _verilog_generic(code: str) -> str:
    module = re.search(r"\bmodule\s+([A-Za-z_]\w*)", code or "")
    name = module.group(1) if module else "dut"
    return _code(
        f'''
        `timescale 1ns / 1ps

        module keryx_tb;
            // TODO: 实例化 {name}，补充时钟、复位和输入激励。
            initial begin
                $display("Keryx testbench skeleton for {name}");
                #10;
                $finish;
            end
        endmodule
        '''
    )


def _cpp_generic(code: str) -> str:
    return _code(
        '''
        #ifndef KERYX_TEST
        #define KERYX_TEST
        #endif

        #include <cassert>
        #include <iostream>
        #include "solution.cpp"

        int main() {
            // TODO: 根据实际函数签名补充断言。
            std::cout << "test skeleton\\n";
            return 0;
        }
        '''
    )


def _code_matches_task(code: str, task: str, language: str) -> bool:
    markers = TASK_MARKERS.get(task, {})
    if language not in markers:
        return False
    return markers[language] in (code or "")


def _detect_task_from_code(code: str, language: str) -> str | None:
    for task in TASK_MARKERS:
        if _code_matches_task(code, task, language):
            return task
    return None


def _how_to_run(language: str) -> str:
    return {
        "python": "将生成代码保存为 solution.py，测试保存为 test_solution.py，然后运行：pytest -q",
        "javascript": "将代码保存为 solution.js，测试保存为 solution.test.js，安装 Jest 后运行：npx jest",
        "java": "将代码保存为对应类名.java，测试保存为对应类名Test.java；添加 JUnit 5 依赖后在 IDE 或 Maven 中运行。",
        "cpp": (
            "将代码保存为 solution.cpp，测试保存为 tests.cpp，放在同一目录；"
            "运行：g++ -std=c++17 -DKERYX_TEST tests.cpp -o tests && ./tests"
        ),
        "verilog": (
            "将 RTL 和 testbench 加入 Vivado 工程，用 xsim 运行；"
            "通用环境可用 iverilog -g2012 -o sim tb.v dut.v && vvp sim"
        ),
    }[language]


def generate_tests_offline(
    code: str, language: str, requirement: str = ""
) -> dict:
    task = detect_task(requirement) or _detect_task_from_code(code, language)
    known = bool(
        task
        and language in KNOWN_TESTS.get(task, {})
        and _code_matches_task(code, task, language)
    )

    if known:
        test_code = KNOWN_TESTS[task][language]
        cases = list(TASK_CASES[task])
        note = "测试用例来自该内置示例任务的已定义行为，覆盖正常、边界和错误路径。"
        title = f"{task} 的单元测试"
    else:
        if language == "python":
            test_code = _python_generic(code)
        elif language == "javascript":
            test_code = _javascript_generic(code)
        elif language == "java":
            test_code = _java_generic(code)
        elif language == "verilog":
            test_code = _verilog_generic(code)
        else:
            test_code = _cpp_generic(code)
        cases = ["正常输入（待补充）", "边界输入（待补充）", "非法输入（待补充）"]
        note = (
            "离线模式无法可靠推断任意业务函数的期望值，因此这里只生成测试骨架；"
            "请填写真实输入和断言，或配置大模型后重新生成。"
        )
        title = "单元测试骨架"

    return {
        "title": title,
        "test_code": test_code,
        "framework": FRAMEWORKS[language],
        "cases": cases,
        "how_to_run": _how_to_run(language),
        "task": task or "generic",
        "from_template": known,
        "notes": note,
    }
