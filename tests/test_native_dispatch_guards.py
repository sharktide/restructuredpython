"""Ensure low-overhead dispatch never caches monitoring registrations."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from restructuredpython import native_runtime


class NativeDispatchGuardTests(unittest.TestCase):
    def test_every_monitoring_slot_and_dynamic_registration(self):
        active = set()
        calls = []
        def get_tool(index):
            calls.append(index)
            return "monitor" if index in active else None

        monitoring = SimpleNamespace(get_tool=get_tool)
        native = Mock(return_value=99)
        fallback = Mock(return_value=42)
        # Use a real function for functools.wraps without requiring a native build.
        def original(values):
            return fallback(values)

        with patch.object(native_runtime, "_native", SimpleNamespace(sum_ints=native)), \
                patch.object(native_runtime, "_MONITORING", monitoring), \
                patch.object(native_runtime.sys, "gettrace", return_value=None), \
                patch.object(native_runtime.sys, "getprofile", return_value=None):
            wrapped = native_runtime.native_function("sum_ints")(original)
            self.assertEqual(wrapped([1]), 99)
            self.assertEqual(calls, list(range(6)))
            for slot in range(6):
                active.add(slot)
                calls.clear()
                self.assertEqual(wrapped([1]), 42)
                self.assertEqual(calls, list(range(slot + 1)))
                active.clear()
                calls.clear()
                self.assertEqual(wrapped([1]), 99)
                self.assertEqual(calls, list(range(6)))
            self.assertEqual(native.call_count, 7)
            self.assertEqual(fallback.call_count, 6)

    def test_trace_and_profile_skip_native_and_monitoring(self):
        get_tool = Mock(return_value=None)
        native = Mock(return_value=99)
        def original(values):
            return 42

        with patch.object(native_runtime, "_native", SimpleNamespace(sum_ints=native)), \
                patch.object(native_runtime, "_MONITORING", SimpleNamespace(get_tool=get_tool)):
            wrapped = native_runtime.native_function("sum_ints")(original)
            for tracing, profiling in ((object(), None), (None, object())):
                with patch.object(native_runtime.sys, "gettrace", return_value=tracing), \
                        patch.object(native_runtime.sys, "getprofile", return_value=profiling):
                    self.assertEqual(wrapped([1]), 42)
            native.assert_not_called()
            get_tool.assert_not_called()
