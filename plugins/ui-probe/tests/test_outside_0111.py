"""0.11.1: three small changes to the outside check, each found by a review of the skill's text.

- A box the rehearsal found on the iOS Simulator is the control only up to a quarter of the app's
  area, as a box found on Android already was; a larger one makes the check unknown.
- No change inside a control's box is judged, so the gate says in a note when the box a judged step
  used covers more than that quarter and half a percent of room: a declared box (taken at any
  size), or the box of a simulator run that a version before 0.11.1 analysed.
- The failure for a step whose run holds no outside record names a missing recording too.

No device and no ffmpeg: the decoder is a stand-in, as in test_outside_0100."""
import sys

sys.dont_write_bytecode = True

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts"))

import test_gate as tg  # noqa: E402
import test_outside_0100 as t100  # noqa: E402
import test_simulator_040 as s040  # noqa: E402
import ui_probe as u  # noqa: E402
import ui_video as v  # noqa: E402

# A simulator's recording whose numbers come out whole: 3 px a point, and an app area of 2124 rows
# between the bars, so a full-width box 531 px (177 points) high is exactly a quarter of it.
SIZE = (1200, 2400)
SCREEN = [400, 800]
QUARTER_PT = 177.0


def sim_outside(frame, scope=None, find=True):
    """outside_sim on one tap of a stand-in simulator run: (the step's outside record, the mock of the
    check). frame: the rehearsal's match in points, or None for a run that holds none; find: whether the
    tap names its target (a tap by position holds no rehearsal frame)."""
    with tempfile.TemporaryDirectory() as root:
        out = Path(root)
        (out / "raw").mkdir()
        (out / "video" / "tap").mkdir(parents=True)
        (out / "video" / "tap" / "video-frames.json").write_text(json.dumps([
            {"i": 0, "pts": 0.0}, {"i": 1, "pts": 0.25}, {"i": 2, "pts": 0.29}]))
        mp4 = out / "raw" / "rec-tap.mp4"
        mp4.write_bytes(b"x")
        rec = {"recording": {"frames": 2}, "resolved": {"frame": frame, "screen": SCREEN} if frame else {}}
        target = {"find": {"text": "x"}} if find else {"x": 0.5, "y": 0.5}
        step = {"id": "tap", "do": "tap", **target, "scope": scope or {"may_change": []}}
        with mock.patch.object(v, "probe_size", return_value=SIZE), \
                mock.patch.object(v, "outside_check", return_value={"box_px": [0, 300, 1200, 900], "strip": None}) as oc:
            return u.outside_sim(out, step, rec, mp4), oc


def android_outside(tree, bounds, find, scope=None, clock="recorder-timestamps", insets=(120, 60),
                    times=(9.0, 9.9, 10.03, 10.11, 10.5, 12.2), unreadable=False):
    """outside_android on one tap of a stand-in Android run, 1080 x 2400 with bars of 120 and 60 px (an
    app area of 1080 x 2220): (the step's outside record, the mock of the check). tree: the window tree
    the lookup read, or None for a run that holds none; bounds: the bounds the lookup matched; times:
    when each recorded frame was shown (the input is at 10.0 s); unreadable: the recording cannot be
    decoded when the check reads it."""
    with tempfile.TemporaryDirectory() as root:
        out = Path(root)
        (out / "raw").mkdir()
        (out / "sheets").mkdir()
        (out / "video-frames.json").write_text(json.dumps([{"i": i, "t": when} for i, when in enumerate(times)]))
        if tree is not None:
            (out / "raw" / "ui-tap.xml").write_text(tree)
        step = {"id": "tap", "do": "tap", "find": find, "scope": scope or {"may_change": []}}
        rec = {"id": "tap", "find": {"bounds_px": list(bounds)}}
        facts = {"width": 1080, "height": 2400, "stable_insets_top_bottom": list(insets) if insets else None}
        check = {"side_effect": v.VideoError("no frame")} if unreadable else {"return_value": {"box_px": [0, 0, 1, 1],
                                                                                             "strip": None}}
        with mock.patch.object(v, "probe_size", return_value=(1080, 2400)), \
                mock.patch.object(v, "outside_check", **check) as oc:
            u.outside_android(out, {"steps": [step]}, {"video": {"clock": clock}}, [rec], facts,
                              {"tap.start": 10.0, "tap.end": 12.0}, out / "raw" / "screen.mp4")
        return rec["outside"], oc


LABEL = [60, 300, 400, 350]


def tree_with(rows):
    """A window tree whose label "x" sits in a clickable element as wide as the screen and `rows` px high."""
    return ('<hierarchy><node bounds="[0,0][1080,2400]" clickable="false">'
            f'<node bounds="[0,200][1080,{200 + rows}]" clickable="true">'
            '<node bounds="[60,300][400,350]" clickable="false" text="x"/></node></node></hierarchy>')


class AndroidBoxCapTest(unittest.TestCase):
    """outside_android: the cap as the analysis of a run applies it, a quarter of the app's own area
    (the screen less its system bars). 0.10.0's rule; no test ran it where a run is analysed."""

    def test_a_clickable_element_of_exactly_a_quarter_is_the_control(self):
        got, oc = android_outside(tree_with(555), LABEL, {"text": "x"})          # 555 of 2220 rows
        self.assertIsNone(got["unknown"])
        self.assertEqual(got["box_source"], "the smallest clickable ancestor of the matched element")
        self.assertEqual(oc.call_args.args[4], [0, 200, 1080, 755])
        oc.assert_called_once()

    def test_one_over_a_quarter_of_the_apps_area_is_unknown(self):
        """590 rows: over a quarter of the app's area (555) and under a quarter of the whole screen (600),
        so the cap is measured on the app's area and not on the screen."""
        for rows in (556, 590, 1200):
            got, oc = android_outside(tree_with(rows), LABEL, {"text": "x"})
            self.assertEqual(got["unknown"], f"the control's box is unknown: {u.CONTROL_TOO_LARGE}", rows)
            oc.assert_not_called()

    def test_a_declared_box_is_taken_at_any_size_here_too(self):
        got, oc = android_outside(tree_with(1200), LABEL, {"text": "x"}, {"control": [0.0, 0.0, 1.0, 1.0], "may_change": []})
        self.assertIsNone(got["unknown"])
        self.assertEqual(got["box_source"], "declared")
        oc.assert_called_once()


class SimulatorBoxCapTest(unittest.TestCase):
    """outside_sim: the frame of the element the rehearsal matched, up to CONTROL_AREA_MAX of the app."""

    def test_the_numbers_of_this_file(self):
        rows = v.app_rows(SIZE[1], u.SIM_BARS_PERMILLE[0] / 1000, u.SIM_BARS_PERMILLE[1] / 1000)
        self.assertEqual(rows, (168, 2292))
        self.assertEqual(u.CONTROL_AREA_MAX * (rows[1] - rows[0]), QUARTER_PT * 3)

    def test_a_found_box_over_a_quarter_of_the_app_is_unknown(self):
        got, oc = sim_outside([0.0, 100.0, 400.0, QUARTER_PT + 1.0])
        self.assertEqual(got["unknown"], f"the control's box is unknown: {u.REHEARSAL_TOO_LARGE}")
        self.assertEqual(got["box_source"], u.REHEARSAL_TOO_LARGE)     # the reason, as Android records it
        self.assertIn("declare 'scope.control'", got["unknown"])
        oc.assert_not_called()                                         # nothing is judged against such a box

    def test_exactly_a_quarter_is_judged(self):
        got, oc = sim_outside([0.0, 100.0, 400.0, QUARTER_PT])
        self.assertIsNone(got["unknown"])
        self.assertEqual(got["box_source"], "the rehearsal's match")
        oc.assert_called_once()

    def test_a_frame_that_reaches_into_a_system_bar_is_measured_whole(self):
        """The cap compares the element's whole frame with the app's area, as Android compares a node's."""
        inside = [0.0, 500.0, 400.0, QUARTER_PT]                       # wholly between the bars: a quarter
        low = [0.0, 800.0 - QUARTER_PT - 1.0, 400.0, QUARTER_PT + 1.0]  # one point more, ending at the screen's edge
        self.assertIsNone(sim_outside(inside)[0]["unknown"])
        self.assertIn("larger than a quarter", sim_outside(low)[0]["unknown"])

    def test_a_declared_box_is_taken_at_any_size(self):
        got, oc = sim_outside([0.0, 100.0, 400.0, 700.0], {"control": [0.0, 0.0, 1.0, 1.0], "may_change": []})
        self.assertIsNone(got["unknown"])
        self.assertEqual(got["box_source"], "declared")
        oc.assert_called_once()
        got, _ = sim_outside(None, {"control": [0.0, 0.0, 1.0, 1.0], "may_change": []})   # and needs no rehearsal frame
        self.assertEqual(got["box_source"], "declared")

    def test_the_cap_is_androids(self):
        """One number for both platforms, and both messages name the remedy."""
        tree = ('<hierarchy><node bounds="[0,0][1080,2400]" clickable="false">'
                '<node bounds="[0,100][1080,1300]" clickable="true" text="x"/></node></hierarchy>')
        box, why = u.clickable_box(tree, [0, 100, 1080, 1300], u.CONTROL_AREA_MAX * 1080 * 2400, {"text": "x"})
        self.assertIsNone(box)
        self.assertEqual(why, u.CONTROL_TOO_LARGE)
        for message in (u.CONTROL_TOO_LARGE, u.REHEARSAL_TOO_LARGE):
            self.assertIn("larger than a quarter of the app's area: declare 'scope.control'", message)

    def test_the_gate_fails_it_as_unknown_with_the_remedy(self):
        """The record outside_sim writes for a box over the cap, as the simulator's gate reads it."""
        record, _ = sim_outside([0.0, 100.0, 400.0, QUARTER_PT + 1.0])
        res = sim_gate({"may_change": []}, record)
        said = [x["message"] for x in res["violations"] if x["check"] == "outside"]
        self.assertEqual(said, [f"unknown: the control's box is unknown: {u.REHEARSAL_TOO_LARGE}"])
        self.assertEqual(box_notes(res), [])


class BoxWithNoSizeTest(unittest.TestCase):
    """run_outside: a box with no pixel in it is unknown, whatever its source. Nothing can be judged against
    it, and drawing the sheet for it raised an error that nothing caught (0.10.0 and 0.11.0)."""

    def test_a_rehearsals_match_of_no_size(self):
        for frame in ([300.0, 100.0, 0.0, 44.0], [300.0, 100.0, 120.0, 0.0], [300.0, 100.0, -400.0, 44.0],
                      [300.0, 600.0, -400.0, -(QUARTER_PT + 50.0)], [300.0, 100.0, 0.2, 44.0]):
            got, oc = sim_outside(frame)
            self.assertEqual(got["unknown"], f"the control's box is unknown: {u.BOX_NO_SIZE}", frame)
            self.assertEqual(got["box_source"], "the rehearsal's match")
            oc.assert_not_called()
        self.assertIsNone(sim_outside([300.0, 100.0, 1.0, 1.0])[0]["unknown"])       # a point each way is a size

    def test_a_declared_box_under_a_pixel(self):
        tiny = {"control": [0.5, 0.5, 0.5004, 0.6], "may_change": []}                 # 0.43 px wide at 1080
        u.validate_scenario({"name": "x", "package": "com.example.app",
                             "steps": [{"id": "tap", "do": "tap", "find": {"text": "x"}, "scope": tiny}]})
        got, oc = android_outside(tree_with(300), LABEL, {"text": "x"}, tiny)
        self.assertEqual(got["unknown"], f"the control's box is unknown: {u.BOX_NO_SIZE}")
        self.assertEqual(got["box_source"], "declared")
        oc.assert_not_called()

    def test_an_element_of_no_size_found_on_android(self):
        tree = ('<hierarchy><node bounds="[0,0][1080,2400]" clickable="false">'
                '<node bounds="[60,300][60,350]" clickable="false" text="x"/></node></hierarchy>')
        got, oc = android_outside(tree, [60, 300, 60, 350], {"text": "x"})
        self.assertEqual(got["unknown"], f"the control's box is unknown: {u.BOX_NO_SIZE}")
        self.assertEqual(got["box_source"], "the matched element (nothing clickable holds it)")
        oc.assert_not_called()

    def test_the_error_the_guard_prevents(self):
        """The check itself, asked to draw its sheet for a box of no width, raises; run_outside catches a
        recording's errors only, so the analysis of the run stopped there."""
        base = t100.screen()
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ValueError):
                t100.check([base, base], [30.0], box=(900, 600, 900, 660), strip=Path(root) / "outside-x.png")

    def test_the_gate_fails_it_as_unknown(self):
        record, _ = sim_outside([300.0, 100.0, 0.0, 44.0])
        said = [x["message"] for x in sim_gate({"may_change": []}, record)["violations"] if x["check"] == "outside"]
        self.assertEqual(said, [f"unknown: the control's box is unknown: {u.BOX_NO_SIZE}"])
        self.assertIn("declare a 'scope.control' that has a size", u.BOX_NO_SIZE)


def gate(control, record=None, **in_record):
    """The Android gate on one step with `scope`, as GateTest of test_outside_0100 builds it. A run
    records the box it used, so the record holds the scenario's declared box unless in_record says
    otherwise (`box=...` for another box, `box=None` for a record that holds none)."""
    scn = copy.deepcopy(tg.SCN)
    scn["steps"][0]["scope"] = {"may_change": [], **({"control": control} if control else {})}
    steps = tg.base_steps()
    if record is not ...:
        record = record or t100.outside()
        if control and not record.get("unknown"):
            record["box"] = list(control)
        record.update(in_record)
        if record.get("box", ...) is None:
            del record["box"]
        steps[1]["outside"] = record
    return u.gate_run(tg.make_run(steps, [tg.vstep("idle")]), scn, tg.DEFAULTS)


def sim_gate(scope, record):
    """The simulator's gate on one tap with `scope` and that outside record."""
    scn = {"name": "Sim", "package": s040.BUNDLE, "steps": [{"id": "tap", "do": "tap", "x": 0.5, "y": 0.5, "scope": scope}]}
    run = s040.sim_run()
    run["steps"][1] = {**run["steps"][1], "id": "tap", "kind": "tap", "app_state": 4,
                       "agent": {"reply": {"ok": True}}, "outside": record}
    return u.gate_sim_run(run, scn, dict(u.GATE_DEFAULTS))


def box_notes(res):
    return [n for n in res["notes"] if "the control's box (" in n]


class LargeBoxNoteTest(unittest.TestCase):
    def test_a_declared_box_over_a_quarter_gets_a_note(self):
        res = gate([0.0, 0.2, 1.0, 0.8])
        self.assertEqual(res["verdict"], "PASS")
        self.assertEqual(len(box_notes(res)), 1, res["notes"])
        self.assertTrue(box_notes(res)[0].endswith(
            "the control's box (declared) covers 60 % of the app's area (a box found on the screen may cover 25 % at "
            "most): no change inside it is judged"), box_notes(res)[0])

    def test_a_quarter_exactly_and_a_small_box_get_none(self):
        for control in ([0.0, 0.0, 0.5, 0.5], [0.0, 0.0, 1.0, 0.25], [0.4, 0.4, 0.6, 0.6], [0.3, 0.1, 0.8, 0.6]):
            self.assertEqual(box_notes(gate(control)), [], control)

    def test_the_room_for_whole_pixels(self):
        """A run records its box in whole pixels, so a declared quarter may read a little over: up to
        half a percent of the app's area over the cap there is no note, and beyond it there is one."""
        self.assertEqual(u.CONTROL_AREA_SLACK, 0.005)
        self.assertEqual(box_notes(gate([0.0, 0.0, 0.5, 0.5], box=[0.0, 0.0, 0.5005, 0.5005])), [])     # 25.05 %
        self.assertEqual(box_notes(gate([0.0, 0.0, 0.5, 0.5], box=[0.0, 0.0, 0.5, 0.5098])), [])        # 25.49 %
        said = box_notes(gate([0.0, 0.0, 0.5, 0.5], box=[0.0, 0.0, 0.5, 0.512]))                        # 25.6 %
        self.assertEqual(len(said), 1)
        self.assertIn("covers 25.6 % of the app's area", said[0])

    def test_the_share_it_says_is_never_the_cap_nor_the_threshold(self):
        """Rounded up to a tenth of a percent: a box just over 25.5 % reads 25.6 %, never "25.5 %"."""
        for height, shown in ((0.5100000002, "25.6"), (0.51008, "25.6"), (0.5102, "25.6"), (0.52, "26"), (0.6, "30"),
                              (0.6002, "30.1")):
            said = box_notes(gate([0.0, 0.0, 0.5, height]))
            self.assertEqual(len(said), 1, height)
            self.assertIn(f"covers {shown} % of the app's area", said[0])
        self.assertIn("covers 100 % of", box_notes(gate([0.0, 0.0, 1.0, 1.0]))[0])

    def test_it_reads_the_box_the_run_used_not_the_scenario_of_today(self):
        """`gate --scenario` takes a revised scenario: the note is about what the analysis excused."""
        large_then = box_notes(gate([0.4, 0.4, 0.6, 0.6], box=[0.0, 0.2, 1.0, 0.8]))     # the run used 60 %
        self.assertEqual(len(large_then), 1)
        self.assertIn("covers 60 % of the app's area", large_then[0])
        self.assertEqual(box_notes(gate([0.0, 0.2, 1.0, 0.8], box=[0.4, 0.4, 0.6, 0.6])), [])   # the run used 4 %

    def test_a_record_that_holds_no_box_is_read_by_the_scenarios(self):
        """No version writes such a record; a hand-made one is still read, by the declared box."""
        said = box_notes(gate([0.0, 0.2, 1.0, 0.8], box=None))
        self.assertEqual(len(said), 1)
        self.assertIn("covers 60 % of the app's area", said[0])
        self.assertEqual(box_notes(gate(None, box_source="the matched element, which is clickable")), [])

    def test_a_box_found_by_an_older_analysis_gets_the_note_and_the_remedy(self):
        """A simulator run that 0.10.0 or 0.11.0 analysed may hold a judged record with a large found box."""
        said = box_notes(gate(None, box=[0.0, 0.1, 1.0, 0.7], box_source="the rehearsal's match"))
        self.assertEqual(len(said), 1)
        self.assertIn("the control's box (the rehearsal's match) covers 60 % of the app's area", said[0])
        self.assertTrue(said[0].endswith("no change inside it is judged; a version before 0.11.1 analysed this run: "
                                         "run `ui-probe analyze` on it again"), said[0])
        self.assertEqual(box_notes(gate(None, box=[0.1, 0.1, 0.5, 0.2],
                                        box_source="the smallest clickable ancestor of the matched element")), [])

    def test_the_remedy_is_only_for_a_box_a_rehearsal_found(self):
        """No Android version took a found box over the cap, so "analyse again" would be false advice there;
        a declared box is not capped by any analysis."""
        for source in ("declared", "the smallest clickable ancestor of the matched element", None):
            said = box_notes(gate(None, box=[0.0, 0.1, 1.0, 0.7], box_source=source))
            self.assertEqual(len(said), 1, source)
            self.assertTrue(said[0].endswith("no change inside it is judged"), said[0])
        self.assertIn("the control's box (source not recorded) covers", box_notes(gate(None, box=[0.0, 0.1, 1.0, 0.7],
                                                                                      box_source=None))[0])

    def test_only_the_part_inside_the_apps_area_is_counted(self):
        """The record's box is in fractions of the app's area; a box that reaches into a system bar reads
        under 0 or over 1 there, and the share the note says is of the app's area."""
        said = box_notes(gate(None, box=[0.0, -0.05, 1.0, 0.3], box_source="declared"))        # 30 % inside
        self.assertEqual(len(said), 1)
        self.assertIn("covers 30 % of the app's area", said[0])
        self.assertEqual(box_notes(gate(None, box=[0.0, -0.05, 1.0, 0.22], box_source="declared")), [])   # 22 % inside
        self.assertIn("covers 100 % of the app's area", box_notes(gate(None, box=[-3.0, -3.0, 4.0, 4.0]))[0])

    def test_a_box_that_is_not_four_numbers_is_left_alone(self):
        for bad in ([0, 0, None, 1], [0, 0, 1], "all", [0, 0, True, 1], [0, 0, "1", 1]):
            res = gate(None, box=bad)
            self.assertEqual(res["verdict"], "PASS", bad)
            self.assertEqual(box_notes(res), [], bad)

    def test_with_the_whole_screen_allowed_there_is_nothing_to_add(self):
        record = t100.outside()
        record["control"] = {"judged": False, "moved": False, "not_judged": "the whole screen may change"}
        self.assertEqual(box_notes(gate([0.0, 0.0, 1.0, 1.0], record)), [])
        self.assertEqual(len(box_notes(gate([0.0, 0.0, 1.0, 1.0]))), 1)      # the same box when the step is judged

    def test_the_note_changes_no_verdict(self):
        small = gate([0.4, 0.4, 0.6, 0.6], t100.outside(still_there=True, came_back=True))
        large = gate([0.0, 0.2, 1.0, 0.8], t100.outside(still_there=True, came_back=True))
        self.assertEqual(large["verdict"], "FAIL")
        self.assertEqual([(x["check"], x["rule"], x["message"]) for x in large["violations"]],
                         [(x["check"], x["rule"], x["message"]) for x in small["violations"]])
        self.assertEqual(len(box_notes(large)), 1)

    def test_an_unknown_check_gets_no_note(self):
        res = gate([0.0, 0.2, 1.0, 0.8], {"unknown": "the recording could not be read for it: x", "box_source": None})
        self.assertEqual([x["check"] for x in res["violations"]], ["outside"])
        self.assertEqual(box_notes(res), [])

    def test_the_simulator_gate_says_it_too(self):
        record = t100.outside()
        record["box"] = [0.0, 0.0, 1.0, 1.0]
        res = sim_gate({"control": [0.0, 0.0, 1.0, 1.0], "may_change": []}, record)
        self.assertTrue(any("the control's box (declared) covers 100 % of the app's area" in n for n in res["notes"]),
                        res["notes"])
        old = t100.outside()
        old.update(box=[0.0, 0.1, 1.0, 0.7], box_source="the rehearsal's match")
        said = box_notes(sim_gate({"may_change": []}, old))
        self.assertEqual(len(said), 1)
        self.assertIn("run `ui-probe analyze` on it again", said[0])


class NoRecordMessageTest(unittest.TestCase):
    def test_it_names_a_missing_recording_too(self):
        res = gate([0.4, 0.4, 0.6, 0.6], ...)
        message = res["violations"][0]["message"]
        self.assertEqual(res["violations"][0]["check"], "outside")
        self.assertIn("the run holds no outside check for this step (an analysis from before 0.10.0, one made with "
                      "another scenario, or a run whose recording is missing or could not be used)", message)
        self.assertIn("run `ui-probe analyze`, and look at the run's recording if that changes nothing", message)


class DocsTest(unittest.TestCase):
    def test_documented(self):
        root = Path(u.HERE).parent
        readme = " ".join((root / "README.md").read_text().split())
        for phrase in (u.REHEARSAL_TOO_LARGE, "A declared `control` is not capped",
                       "that cap applies when a run is analysed",
                       "for a box less than a pixel wide or high in the recording, whatever its source",
                       "for a box a rehearsal found it says to analyse the run again",
                       "(`ui-probe analyze`, or `ui-probe sheet`, which analyses too)",
                       "or the run holds no outside check for the step"):
            self.assertIn(phrase, readme, phrase)
        changelog = " ".join((root / "CHANGELOG.md").read_text().split("## 0.11.0")[0].split())
        for phrase in ("a box the rehearsal found that is larger than a quarter", "The gate now adds a note",
                       "run `ui-probe analyze` again on a simulator run with `scope`",
                       "names a third cause, a run whose recording is missing or could not be used"):
            self.assertIn(phrase, changelog, phrase)


if __name__ == "__main__":
    unittest.main()
