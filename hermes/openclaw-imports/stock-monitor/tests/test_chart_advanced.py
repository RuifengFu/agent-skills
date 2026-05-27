#!/usr/bin/env python3
"""
Advanced Chart Feature Test Suite
测试高级图表功能的性能和正确性
"""

import requests
import time
import json
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE_URL = "http://localhost:5001"

class ChartTester:
    def __init__(self):
        self.results = []
        
    def test_endpoint(self, name, method, path, expected_status=200, **kwargs):
        """Test a single endpoint"""
        url = f"{BASE_URL}{path}"
        start = time.time()
        try:
            if method == "GET":
                resp = requests.get(url, timeout=30, **kwargs)
            elif method == "POST":
                resp = requests.post(url, timeout=30, **kwargs)
            else:
                return {"name": name, "status": "ERROR", "error": f"Unknown method: {method}"}
            
            elapsed = time.time() - start
            success = resp.status_code == expected_status
            
            return {
                "name": name,
                "status": "PASS" if success else "FAIL",
                "elapsed_ms": round(elapsed * 1000, 2),
                "status_code": resp.status_code,
                "size_kb": round(len(resp.content) / 1024, 2) if resp.content else 0
            }
        except Exception as e:
            return {
                "name": name,
                "status": "ERROR",
                "error": str(e),
                "elapsed_ms": round((time.time() - start) * 1000, 2)
            }
    
    def test_api_stock_history(self, code="000001", days=90):
        """Test stock history API with different time ranges"""
        return self.test_endpoint(
            f"History API ({code}, {days} days)",
            "GET",
            f"/api/stock/{code}/history?days={days}"
        )
    
    def test_api_analyze(self, code="000001"):
        """Test stock analysis API"""
        return self.test_endpoint(
            f"Analyze API ({code})",
            "GET",
            f"/api/analyze/{code}"
        )
    
    def test_chart_page(self):
        """Test advanced chart page loading"""
        return self.test_endpoint(
            "Advanced Chart Page",
            "GET",
            "/chart-advanced"
        )
    
    def test_static_js(self):
        """Test chart-enhanced.js loading"""
        return self.test_endpoint(
            "Chart Enhanced JS",
            "GET",
            "/static/chart-enhanced.js"
        )
    
    def run_all_tests(self):
        """Run all tests"""
        print("=" * 60)
        print("高级图表功能测试套件")
        print("=" * 60)
        
        tests = [
            self.test_chart_page,
            self.test_static_js,
            lambda: self.test_api_stock_history("000001", 30),
            lambda: self.test_api_stock_history("000001", 90),
            lambda: self.test_api_stock_history("000001", 180),
            lambda: self.test_api_analyze("000001"),
            lambda: self.test_api_analyze("000002"),
        ]
        
        results = []
        for test in tests:
            result = test()
            results.append(result)
            status_icon = "✅" if result["status"] == "PASS" else "❌"
            print(f"{status_icon} {result['name']}: {result['status']} ({result.get('elapsed_ms', 0)}ms)")
            if "size_kb" in result:
                print(f"   Response size: {result['size_kb']} KB")
        
        print("=" * 60)
        
        # Summary
        passed = sum(1 for r in results if r["status"] == "PASS")
        failed = sum(1 for r in results if r["status"] == "FAIL")
        errors = sum(1 for r in results if r["status"] == "ERROR")
        
        print(f"\n测试结果汇总:")
        print(f"  通过: {passed}")
        print(f"  失败: {failed}")
        print(f"  错误: {errors}")
        print(f"  总计: {len(results)}")
        
        # Performance metrics
        times = [r.get("elapsed_ms", 0) for r in results if "elapsed_ms" in r]
        if times:
            print(f"\n性能指标:")
            print(f"  平均响应时间: {sum(times)/len(times):.2f}ms")
            print(f"  最大响应时间: {max(times):.2f}ms")
            print(f"  最小响应时间: {min(times):.2f}ms")
        
        return results

    def stress_test_history_api(self, concurrent=10, total=50):
        """Stress test the history API"""
        print("\n" + "=" * 60)
        print(f"压力测试: 历史数据API (并发: {concurrent}, 总数: {total})")
        print("=" * 60)
        
        codes = ["000001", "000002", "000858", "600519", "300750"] * (total // 5 + 1)
        codes = codes[:total]
        
        start = time.time()
        results = []
        
        with ThreadPoolExecutor(max_workers=concurrent) as executor:
            futures = {executor.submit(self.test_api_stock_history, code): code for code in codes}
            for future in as_completed(futures):
                result = future.result()
                results.append(result)
        
        total_time = time.time() - start
        times = [r.get("elapsed_ms", 0) for r in results if "elapsed_ms" in r]
        passed = sum(1 for r in results if r["status"] == "PASS")
        
        print(f"总耗时: {total_time:.2f}s")
        print(f"成功率: {passed}/{len(results)} ({passed/len(results)*100:.1f}%)")
        print(f"平均响应: {sum(times)/len(times):.2f}ms")
        print(f"QPS: {len(results)/total_time:.2f}")
        
        return results

if __name__ == "__main__":
    tester = ChartTester()
    
    # Run basic tests
    results = tester.run_all_tests()
    
    # Run stress test (optional, can be disabled)
    # tester.stress_test_history_api(concurrent=5, total=20)
    
    print("\n✅ 测试完成")
