from services.seedvc_worker import _cpu_memory_error, MIN_CPU_AVAILABLE_GB


def test_cpu_seedvc_rejects_low_available_memory():
    problem = _cpu_memory_error(False, int(2.5 * 1024**3))
    assert problem is not None
    assert "6.0 GB" in problem
    assert "2.5 GB" in problem


def test_cpu_seedvc_allows_sufficient_memory_and_cuda():
    enough = int(MIN_CPU_AVAILABLE_GB * 1024**3)
    assert _cpu_memory_error(False, enough) is None
    assert _cpu_memory_error(True, 0) is None
