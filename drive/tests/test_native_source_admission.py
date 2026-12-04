"""Authored source-admission boundaries; no retail files or native process."""
import copy
import importlib.util
from pathlib import Path
import unittest

MODULE = Path(__file__).resolve().parents[1] / "native_route.py"
spec = importlib.util.spec_from_file_location("native_source_route", MODULE)
route = importlib.util.module_from_spec(spec)
spec.loader.exec_module(route)


class NavigationGoalTests(unittest.TestCase):
    def setUp(self):
        scope = {"requested": True, "installed": True, "frame_callback_bound": True,
            "extra_SDK_queries": False, "native_getter_calls": False,
            "game_state_writes": False, "position_writes": False,
            "original_file_mutated": False, "source_admitted": False,
            "route_admitted": False, "frame_authority_fault": False}
        hero = {"address": 0x30002000, "ref": 1, "type": 1,
            "game_root": 0x30001000, "manager_root": 0x30001100,
            "ref_vector": [0x30001200, 0x30001208, 0x30001208],
            "world_u32": [10000, 20000]}
        source = {"frame": 10, "available": True, "pre_post_stable": True,
            "hero": hero, "pointer": {"root": 0x30003000,
                "xy": [449, 500], "xy_u32": [449, 500]},
            "pan": {"root": 0x30004000, "view": 0x30004100,
                "xy": [0, 0], "xy_u32": [0, 0]},
            "clock": {"root": 0x30005000, "seconds_words": [0, 0x404B8000]}}
        goal = {"kind": "post_goal", "site_pc": 0x082499B3, "corroborated": True,
            "frame": 10, "recipient": hero["address"], "command": hero["address"] + 340,
            "actual_goal_u32": [10053, 20147], "executed_pointer_u32": [449, 500],
            "executed_pan_u32": [0, 0], "source": copy.deepcopy(source)}
        self.state = {"frame": 10, "hero": {"address": hero["address"], "ref": 1,
                "type": 1, "position": {"world_x": 10000, "world_y": 20000}},
            "navigation_trace": scope, "navigation": {"context": copy.deepcopy(scope),
                "source": source, "same_frame_steering_available": True, "steering": goal}}

    def test_negative_odd_delta_truncates_toward_zero_not_floor(self):
        route.validate_navigation_capture(self.state, True)
        self.state["navigation"]["steering"]["actual_goal_u32"][1] = 20148
        with self.assertRaises(ValueError):
            route.validate_navigation_capture(self.state, True)

    def test_pre_goal_observation_cannot_supply_a_goal(self):
        goal = self.state["navigation"]["steering"]
        goal["kind"] = "post_pan"
        goal["actual_goal_u32"] = None
        with self.assertRaises(ValueError):
            route.validate_navigation_capture(self.state, True)

    def test_goal_source_must_be_available_and_same_actor_frame(self):
        for key, value in (("available", False), ("frame", 9)):
            with self.subTest(key=key):
                state = copy.deepcopy(self.state)
                state["navigation"]["steering"]["source"][key] = value
                with self.assertRaises(ValueError):
                    route.validate_navigation_capture(state, True)
        self.state["navigation"]["steering"]["source"]["hero"]["ref"] = 2
        with self.assertRaises(ValueError):
            route.validate_navigation_capture(self.state, True)


class GameplayAuthorityTests(unittest.TestCase):
    def test_disabled_or_dropped_observation_cannot_be_capture_evidence(self):
        scope = {"requested": True, "installed": True, "disabled": False,
            "extra_SDK_queries": False, "native_getter_calls": False,
            "forced_data_state": False, "RNG_calls": False,
            "original_file_mutated": False, "source_gate_qualified": False,
            "native_route_qualified": False, "records": 4, "logged": 4,
            "dropped": 0, "refusals": 0}
        state = {"frame": 10, "gameplay_trace": scope,
            "gameplay": {"scope": copy.deepcopy(scope), "frame": 10,
                "exactframe": True, "pending_records": 0}}
        route.validate_gameplay_capture(state, True)
        for key, value in (("disabled", True), ("dropped", 1)):
            with self.subTest(key=key):
                refused = copy.deepcopy(state)
                refused["gameplay_trace"][key] = value
                refused["gameplay"]["scope"][key] = value
                with self.assertRaises(ValueError):
                    route.validate_gameplay_capture(refused, True)


class FontWindowAdmissionTests(unittest.TestCase):
    def test_unfulfilled_or_unavailable_frame_cannot_supply_font_evidence(self):
        scope = {"requested": True, "installed": True, "disabled": False,
            "native_getter_calls": False, "game_state_writes": False,
            "source_gate_qualified": False, "native_route_qualified": False,
            "extra_SDK_queries": False, "RNG_calls": False,
            "library_implementation_decoded": False, "frame_callback_bound": True,
            "records": 4, "logged": 4, "dropped": 0, "refusals": 0}
        payload = {"scope": scope, "frame": 10, "exactframe": True,
            "capture_requested": True, "capture_fulfilled": True,
            "window_available": True, "first_serial": 1, "last_serial": 4,
            "pending_records": 0}
        state = {"frame": 10, "font_trace": scope, "font": payload}
        route.validate_auxiliary_source_capture(state, "font", True)
        for key in ("capture_requested", "capture_fulfilled", "window_available"):
            for value in (False, None, 1):
                with self.subTest(key=key, value=value):
                    refused = copy.deepcopy(state)
                    refused["font"][key] = value
                    with self.assertRaises(ValueError):
                        route.validate_auxiliary_source_capture(refused, "font", True)


class SelectiveObservationTests(unittest.TestCase):
    def setUp(self):
        scope = {"requested": True, "installed": True, "disabled": False,
            "native_getter_calls": False, "game_state_writes": False,
            "source_gate_qualified": False, "native_route_qualified": False,
            "extra_SDK_queries": False, "RNG_calls": False,
            "library_implementation_decoded": False, "frame_callback_bound": True,
            "records": 4, "logged": 4, "dropped": 0, "refusals": 0}
        self.state = {"frame": 10, "wanted_ms": 100,
            "observation_request": {"font": False, "scene": False},
            "font_trace": scope, "font": {"scope": scope, "frame": 10,
                "exactframe": True, "capture_requested": False,
                "capture_fulfilled": False, "window_available": False,
                "first_serial": 0, "last_serial": 0, "pending_records": 0}}

    def validate(self, state=None, observers=(), enabled=("font",)):
        route.validate_observation_selection(self.state if state is None else state,
            observers, enabled)

    def request_font(self):
        self.state["observation_request"]["font"] = True
        self.state["font"].update(frame=10, exactframe=True, capture_requested=True,
            capture_fulfilled=True, window_available=True, first_serial=1, last_serial=4)

    def test_installed_font_scope_does_not_request_an_ordinary_frame(self):
        self.validate()
        for key, value in (("capture_requested", True), ("capture_fulfilled", True),
                ("window_available", True), ("frame", 9)):
            with self.subTest(key=key):
                state = copy.deepcopy(self.state)
                state["font"][key] = value
                with self.assertRaises(ValueError):
                    self.validate(state)

    def test_requested_font_requires_current_frame_and_available_window(self):
        self.request_font()
        self.validate(observers=("font",))
        for key, value in (("frame", 9), ("capture_requested", False),
                ("capture_fulfilled", False), ("window_available", False)):
            state = copy.deepcopy(self.state)
            state["font"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.validate(state, ("font",))

    def test_selection_forgery_missing_channel_and_untyped_flags_refuse(self):
        for request in (None, {}, {"font": True, "scene": False},
                {"font": 0, "scene": False}, {"font": False, "scene": 0},
                {"font": False, "scene": False, "cursor": False}):
            state = copy.deepcopy(self.state)
            state["observation_request"] = request
            with self.subTest(request=request), self.assertRaises(ValueError):
                self.validate(state)
        with self.assertRaises(ValueError):
            self.validate(observers=("font",), enabled=())
        state = copy.deepcopy(self.state)
        del state["font"]
        with self.assertRaises(ValueError):
            self.validate(state)

    def test_budget_disabled_font_refuses_even_on_ordinary_frame(self):
        for requested in (False, True):
            if requested:
                self.request_font()
            for key, value in (("disabled", True), ("dropped", 1),
                    ("budget_dropped_records", 1), ("stop_reason", "budget")):
                state = copy.deepcopy(self.state)
                state["font_trace"][key] = value
                with self.subTest(requested=requested, key=key), self.assertRaises(ValueError):
                    self.validate(state, ("font",) if requested else ())

    def test_scene_selection_is_bound_to_current_frame_and_declared_phase(self):
        scope = {"requested": True, "installed": True, "frame_authority": "autopilot",
            **{key: False for key in ("extra_SDK_queries", "SDK_implementation_inspected",
                "game_state_write", "original_file_mutated", "source_admitted", "route_qualified")}}
        self.state.update(bridge_scene_context=scope,
            bridge_scene={"available": False, "prior_frame_reused": False})
        self.validate(enabled=("font", "scene"))
        state = copy.deepcopy(self.state)
        state["bridge_scene"]["available"] = True
        with self.assertRaises(ValueError):
            self.validate(state, enabled=("font", "scene"))
        state = copy.deepcopy(self.state)
        del state["bridge_scene_context"]
        with self.assertRaises(ValueError):
            self.validate(state, enabled=("font", "scene"))
        self.state["observation_request"]["scene"] = True
        self.state["bridge_scene"].update(available=True, collector_complete=True,
            native_frame=10, sequence=1, token="shot-100", binary_sha256=route.LIVE_SHA256,
            source_admitted=False, route_qualified=False,
            sample="sample-0001-frame-0000000010")
        self.validate(observers=("scene",), enabled=("font", "scene"))
        for key, value in (("native_frame", 9), ("available", False),
                ("prior_frame_reused", True)):
            state = copy.deepcopy(self.state)
            state["bridge_scene"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.validate(state, ("scene",), ("font", "scene"))
        with self.assertRaises(ValueError):
            route.validate_observation_selection(self.state, ("scene",),
                ("font", "scene"), bridge_after_ms=101)


class InitialObserverSelectionTests(unittest.TestCase):
    def test_ordered_masks_select_only_named_initial_timestamps(self):
        selection = route.initial_observer_selection([10, 20, 30], "10,30", "20,30",
            font_enabled=True, scene_enabled=True, bridge_after_ms=20)
        self.assertEqual(selection, {10: ["font"], 20: ["scene"], 30: ["font", "scene"]})
        self.assertEqual([route.observer_mask(channels) for channels in selection.values()], [1, 2, 3])

    def test_noncanonical_duplicate_unknown_or_disabled_subsets_refuse(self):
        for text in ("10,10", "30,10", "01", "40", "10,", " 10", "-1", "true"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                route.initial_observer_selection([1, 10, 30], text, "", font_enabled=True)
        for font, scene in (("10", ""), ("", "10")):
            with self.subTest(font=font, scene=scene), self.assertRaises(ValueError):
                route.initial_observer_selection([10], font, scene)
        with self.assertRaises(ValueError):
            route.initial_observer_selection([10], "", "10", scene_enabled=True,
                bridge_after_ms=11)

    def test_font_budget_counts_selected_windows_not_all_screenshots(self):
        shots = list(range(1, 65))
        selected = route.initial_observer_selection(shots, "64", "", font_enabled=True)
        self.assertEqual(sum("font" in channels for channels in selected.values()), 1)
        with self.assertRaises(ValueError):
            route.initial_observer_selection(shots, ",".join(map(str, shots[:32])), "",
                font_enabled=True)

    def test_scene_budget_is_twelve_selected_windows_not_total_shots(self):
        shots = list(range(1, 65))
        selection = route.initial_observer_selection(shots, "",
            ",".join(map(str, shots[:12])), scene_enabled=True)
        self.assertEqual(sum("scene" in channels for channels in selection.values()), 12)
        with self.assertRaises(ValueError):
            route.initial_observer_selection(shots, "", ",".join(map(str, shots[:13])),
                scene_enabled=True)

    def test_unknown_duplicate_and_bool_masks_refuse(self):
        for channels in (["font", "font"], ["scene", "font"], ["cursor"], [], True, "font"):
            with self.subTest(channels=channels):
                if channels == []:
                    self.assertEqual(route.observer_mask(channels), 0)
                else:
                    with self.assertRaises(ValueError):
                        route.observer_mask(channels)


if __name__ == "__main__":
    unittest.main()
