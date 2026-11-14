"""0.11.1: the skill says how to use the step key `scope` and `ui-probe phone record`. This file does two
things about that text.

- It seals each of the two sections with a digest: an edit to either fails until the digest here is
  renewed. Renew it only after reading the changed sentence against the code.
- It tests the code behind many of the sentences, each test beside the sentence it is about: a number
  against its constant, the example against the scenario check, where a control's box comes from against
  the functions that find it, the table against the failures the gate reports, a refusal against the
  function that refuses, a command against the command line's own usage text. Where nothing can be run
  without a phone it reads the source, or only compares the sentence with the README's or with the
  tool's own message.

What a test establishes is what its assertions do: a sentence quoted here is not thereby proven, and a
sentence no test quotes is held by its section's digest alone. Whitespace is normalised, so line
wrapping does not matter. No device, no recorder."""
import argparse
import contextlib
import copy
import hashlib
import inspect
import io
import json
import re
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "scripts"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(SCRIPTS))

import phone  # noqa: E402
import test_outside_0100 as t100  # noqa: E402
import test_outside_0111 as t111  # noqa: E402
import ui_probe as u  # noqa: E402
import ui_video as v  # noqa: E402

PLUGIN = SCRIPTS.parent
SKILL_RAW = (PLUGIN / "skills" / "ui-probe" / "SKILL.md").read_text()
README_RAW = (PLUGIN / "README.md").read_text()


def flat(text):
    return " ".join(text.split())


SKILL = flat(SKILL_RAW)
README = flat(README_RAW)
PROVENANCE = flat((PLUGIN / "PROVENANCE.md").read_text())


def section(title, raw=SKILL_RAW):
    """The text from the heading `title` to the next heading of the same level."""
    parts = raw.split("\n## ")
    found = [p for p in parts if p.startswith(title + "\n")]
    assert len(found) == 1, (title, len(found))
    return found[0]


def usage(*words):
    """The usage text the command line itself prints for a command."""
    out = subprocess.run([sys.executable, "-B", str(SCRIPTS / "ui_probe.py"), *words, "--help"],
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    return flat(out.stdout)


def gate_messages(step, record):
    """What the gate's outside check says of one step: (failures, notes)."""
    failures, notes = [], []
    u.gate_outside(lambda check, sid, message, **more: failures.append((check, message)), notes, step["id"], step,
                   record)
    return failures, notes


STEP = {"id": "open", "do": "tap", "find": {"text": "x"}, "scope": {"may_change": []}}
# The first cell of each row of the skill's table, by the failure it explains.
ROWS = {
    "moved": "the control moved",
    "still_there": "a change outside the control is still there at the step's end",
    "slid": "a band outside the control slid",
    "came_back": "a change outside the control came back",
    "unknown": "unknown",
    "no record": "the run holds no outside check for this step",
}


# The two sections as they were when every sentence was last read against the code (see the docstring).
SEALS = {
    "A change outside the control": "6a053df10c8a46fc7447d03f34a41005156516817be4dcdd04f56d72a8f5fa12",
    "Recording a cabled iPhone": "be0bfdcfe037b729056667b2816a1ec7ecd7a6c206d20621e0d2c2bc827cdbde",
}


class SealTest(unittest.TestCase):
    def test_no_sentence_of_the_two_sections_changed_unseen(self):
        for title, seal in SEALS.items():
            now = hashlib.sha256(flat(section(title)).encode()).hexdigest()
            self.assertEqual(now, seal, f"the skill's section \"{title}\" changed: read each changed sentence "
                                        f"against the code and the tests below, then set its digest to {now}")

    def test_the_seal_reads_the_text(self):
        """The control of the test above: one word changed gives another digest."""
        text = flat(section("Recording a cabled iPhone"))
        self.assertIn("never its audio port", text)
        changed = text.replace("never its audio port", "always its audio port")
        self.assertNotEqual(hashlib.sha256(changed.encode()).hexdigest(), SEALS["Recording a cabled iPhone"])


class SkillOutsideTest(unittest.TestCase):
    def setUp(self):
        self.raw = section("A change outside the control")
        self.text = flat(self.raw)

    def example(self):
        blocks = re.findall(r"```json\n(.*?)```", self.raw, flags=re.S)
        self.assertEqual(len(blocks), 1)
        return json.loads(blocks[0])

    def test_its_numbers_are_the_codes(self):
        self.assertIn(f"{v.OUTSIDE_MOVE_PX} px or more away at 1080 px wide", self.text)
        self.assertIn("is found, well matched,", self.text)                  # a distance alone is not the rule
        self.assertIn(f"over {(u.CONTROL_AREA_MAX + u.CONTROL_AREA_SLACK) * 100:g} % of the app's area", self.text)
        self.assertIn(f"lasting {v.OUTSIDE_CAME_BACK_MS} ms or more", self.text)
        self.assertEqual(u.CONTROL_AREA_MAX, 0.25)
        self.assertIn("a quarter of the app's area", self.text)
        self.assertEqual(v.OUTSIDE_SETTLE_MS, 500)
        self.assertIn("in the half second before the step's start", self.text)
        self.assertIn(f"widened by one block ({v.block_side(1080)} px at 1080 px wide)", self.text)
        self.assertIn(f"a correlation from {v.OUTSIDE_MOVE_SUSPECT_MIN:g} up to {v.OUTSIDE_MOVE_CORR_MIN:g}", self.text)

    def test_the_defaults_are_replaced_by_the_keys_it_names(self):
        self.assertIn("`move_px_min` and `came_back_ms_min` replace them for a step", self.text)
        for key in ("may_change", "control", "move_px_min", "came_back_ms_min"):
            self.assertIn(key, u.SCOPE_KEYS)
            self.assertIn(f"`{'scope.' if key == 'control' else ''}{key}`", self.text)
        step = dict(STEP, scope={"control": [0.1, 0.1, 0.2, 0.2], "may_change": [], "move_px_min": 12,
                                 "came_back_ms_min": 80})
        u.validate_scenario({"name": "x", "package": "com.example.app", "steps": [step]})
        # and they reach the check: the threshold handed on is the step's, scaled to the recording's width
        allowed, screen, move_px, came_back = u.scope_geometry(step["scope"], 540, (0, 1200))
        self.assertEqual((move_px, came_back, screen), (6.0, 80, False))

    def test_scope_is_for_the_four_kinds_of_step_it_names(self):
        self.assertIn("Give a tap, url, text or key step a `scope`", self.text)
        self.assertEqual(sorted(kind for kind, keys in u.STEP_KEYS.items() if "scope" in keys),
                         ["key", "tap", "text", "url"])

    def test_its_example_is_a_step_the_tool_accepts(self):
        step = self.example()
        self.assertIn("scope", step)
        u.validate_scenario({"name": "x", "package": "com.example.app", "steps": [step]})

    def test_the_example_is_refused_once_its_scope_is_wrong(self):
        """The control of the test above: the validator does read `scope`."""
        step = self.example()
        del step["scope"]["may_change"]
        with self.assertRaises(u.ProbeError) as refused:
            u.validate_scenario({"name": "x", "package": "com.example.app", "steps": [step]})
        self.assertIn("'scope.may_change' is required", str(refused.exception))
        self.assertIn("`may_change` is required and may be empty", self.text)
        u.validate_scenario({"name": "x", "package": "com.example.app", "steps": [dict(STEP, scope={"may_change": []})]})

    def test_the_example_is_the_readmes(self):
        """One example in both places, and the README's is accepted too."""
        raw = section("A change outside the control: `scope`", README_RAW)
        step = json.loads(re.findall(r"```json\n(.*?)```", raw, flags=re.S)[0])
        u.validate_scenario({"name": "x", "package": "com.example.app", "steps": [step]})
        mine = self.example()
        self.assertEqual((step["id"], step["find"], step["scope"]["may_change"]),
                         (mine["id"], mine["find"], mine["scope"]["may_change"]))

    def test_the_table_has_a_row_for_every_failure_the_gate_reports(self):
        cells = [line.split("|")[1].strip() for line in self.raw.splitlines()
                 if line.startswith("| ") and not line.startswith("| `outside` says")]
        self.assertEqual(sorted(cells), sorted(ROWS.values()))
        said = {}
        for rule in ("moved", "still_there", "slid", "came_back"):
            failures, _ = gate_messages(STEP, {"outside": t100.outside(**{rule: True})})
            self.assertEqual(len(failures), 1, (rule, failures))
            said[rule] = failures[0][1]
        said["unknown"] = gate_messages(STEP, {"outside": {"unknown": "the control's box is unknown: x",
                                                             "box_source": None}})[0][0][1]
        said["no record"] = gate_messages(STEP, {})[0][0][1]
        for rule, message in said.items():
            self.assertTrue(message.startswith(ROWS[rule]), (rule, message))
        # every place the check can fail has a row: a new failure in the code needs one here
        self.assertEqual(inspect.getsource(u.gate_outside).count('fail("outside"'), len(ROWS))

    def test_the_notes_it_names_are_the_gates(self):
        self.assertIn('is a note ("below the hand")', self.text)
        record = t100.outside()
        record["changes"] = [{"ended": "came back", "below_the_hand": True, "duration_ms": 33.0, "start_ms": 16.0,
                              "box_px": [60, 800, 700, 1060]}]
        record["control"].update({"shift": [0, -70], "suspected": True, "best_correlation": 0.662})
        failures, notes = gate_messages(STEP, {"outside": record})
        self.assertEqual(failures, [])
        self.assertTrue(any("below the hand" in n for n in notes), notes)
        self.assertTrue(any("the control may have moved" in n and f"{v.OUTSIDE_MOVE_CORR_MIN:g}" in n for n in notes),
                        notes)

    def test_screen_excuses_everything(self):
        self.assertIn('`"screen"` is for a step that leaves the screen: with it nothing of the step is judged',
                      self.text)
        self.assertTrue(v._excused((100, 200), (10, 10, 20, 20), [], True, (20, 180)).all())
        self.assertFalse(v._excused((100, 200), (10, 30, 20, 40), [], False, (20, 180)).all())
        # and in the check itself: a day strip that moves 70 px fails, and with "screen" nothing is judged
        a = t100.day_screen(t100.STRIP_Y, 6, "TUE 9 PICS")
        b = t100.day_screen(t100.STRIP_Y - 70, 2, "WED 13 SAL")
        self.assertTrue(t100.check([a, b], [30.0], box=t100.chip_box(2))["fails"]["moved"])
        allowed = t100.check([a, b], [30.0], box=t100.chip_box(2), screen_=True)
        self.assertEqual((allowed["control"]["judged"], any(allowed["fails"].values())), (False, False))

    def test_no_change_inside_the_box_is_judged_and_its_content_is_the_move(self):
        self.assertIn("No change inside the box, widened by one block (24 px at 1080 px wide), is ever judged, and "
                      "the box's content is what the control's move is judged by", self.text)
        self.assertNotIn("Nothing inside the box", SKILL)
        side = v.block_side(1080)
        excused = v._excused((1080, 2400), (400, 1000, 500, 1060), [], False, (0, 2400))
        self.assertTrue(excused[1000:1060, 400:500].all())                                       # the box
        self.assertTrue(excused[1000 - side, 400 - side] and excused[1059 + side, 499 + side])  # one block around it
        self.assertFalse(excused[1000 - side - 1, 400] or excused[1060 + side, 400])            # and no further
        # the move is read from what the box holds: the chip of the day strip above, found 70 px up
        a = t100.day_screen(t100.STRIP_Y, 6, "TUE 9 PICS")
        b = t100.day_screen(t100.STRIP_Y - 70, 2, "WED 13 SAL")
        self.assertEqual(t100.check([a, b], [30.0], box=t100.chip_box(2))["control"]["shift"], [0, -70])

    def test_the_example_is_androids_and_what_it_says_of_the_simulator_holds(self):
        self.assertIn("(An Android example. On the iOS Simulator a measured run never types, and a field that has had "
                      "focus changes the app for the rest of its life: read the simulator's rules above before a "
                      "measured run taps one.)", self.text)
        self.assertNotIn("never gives a field focus", SKILL + README)       # the tool does not stop a tap on a field
        self.assertIn("a field that has had focus changes the app for the rest of its life", u.SIM_NO_TYPING)
        self.assertIn("a field that has had focus, changes the app for the rest of its life", SKILL)   # the rules above
        self.assertLess(SKILL.index("a field that has had focus, changes the app"), SKILL.index("## A change outside"))

        def sim(step, mode):
            u.validate_scenario({"name": "x", "package": "com.example.app", "steps": [step]}, u.SIM_PLATFORM, mode)

        typing = {"id": "t", "do": "text", "text": "abc"}
        with self.assertRaises(u.ProbeError) as refused:                     # a measured run never types
            sim(typing, "run")
        self.assertIn("a 'text' step is refused in a measured run", str(refused.exception))
        sim(typing, "rehearse")                                              # a rehearsal does
        sim({"id": "f", "do": "tap", "x": 0.5, "y": 0.2}, "run")             # and a tap, on a field or not, is accepted
        self.assertIn("the window moved or shrank for the keyboard", self.text)

    def test_where_the_box_comes_from_on_each_platform(self):
        self.assertIn("from the tap's `find` on Android (the smallest clickable element that holds the match, else "
                      "the match itself) and from the rehearsal's match on the iOS Simulator", self.text)
        row = ('<node bounds="[40,560][1040,690]" clickable="{}">'
               '<node bounds="[60,600][400,650]" clickable="false" text="Reminders"/></node>')
        tree = '<hierarchy><node bounds="[0,0][1080,2400]" clickable="false">{}</node></hierarchy>'
        cap = u.CONTROL_AREA_MAX * 1080 * 2400
        self.assertEqual(u.clickable_box(tree.format(row.format("true")), [60, 600, 400, 650], cap, {"text": "Reminders"}),
                         ([40, 560, 1040, 690], "the smallest clickable ancestor of the matched element"))
        self.assertEqual(u.clickable_box(tree.format(row.format("false")), [60, 600, 400, 650], cap, {"text": "Reminders"}),
                         ([60, 600, 400, 650], "the matched element (nothing clickable holds it)"))
        got, check = t111.sim_outside([20.0, 300.0, 120.0, 44.0])
        self.assertEqual(got["box_source"], "the rehearsal's match")
        self.assertEqual(check.call_args.args[4], [60.0, 900.0, 420.0, 1032.0])        # the match, 3 px a point

    def test_a_step_without_a_box_is_unknown_on_each_platform(self):
        self.assertIn("a tap by position, a url, a text or a key step needs `scope.control`", self.text)
        self.assertIn("The check is unknown, and unknown fails, when the step has no box", self.text)
        got, check = t111.sim_outside(None, find=False)                              # a tap by position, simulator
        self.assertIn("no 'scope.control' declared", got["unknown"])
        check.assert_not_called()
        with tempfile.TemporaryDirectory() as root:                                   # and on Android
            out = Path(root)
            (out / "video-frames.json").write_text(json.dumps([{"i": 0, "t": 9.0}]))
            for step in ({"id": "s", "do": "tap", "x": 0.5, "y": 0.5}, {"id": "s", "do": "url", "url": "app://x"},
                         {"id": "s", "do": "text", "text": "x"}, {"id": "s", "do": "key", "code": "BACK"}):
                rec = {"id": "s"}
                with mock.patch.object(v, "probe_size", return_value=(540, 1200)):
                    u.outside_android(out, {"steps": [dict(step, scope={"may_change": []})]},
                                      {"video": {"clock": "recorder-timestamps"}}, [rec],
                                      {"width": 1080, "height": 2400, "stable_insets_top_bottom": [0, 0]},
                                      {"s.start": 10.0, "s.end": 12.0}, out / "raw" / "screen.mp4")
                self.assertIn("no 'scope.control' declared", rec["outside"]["unknown"], step["do"])
        failures, _ = gate_messages(STEP, {"outside": {"unknown": "the control's box is unknown: x", "box_source": None}})
        self.assertEqual(len(failures), 1)                                            # unknown fails
        self.assertIn("(the step still needs its box, or the check is unknown)", self.text)
        leaves = {"may_change": [{"region": "screen", "reason": "it opens another screen"}]}
        got, check = t111.sim_outside(None, leaves, find=False)                       # "screen" does not stand in for a box
        self.assertIn("no 'scope.control' declared", got["unknown"])
        with tempfile.TemporaryDirectory() as root:                                   # nor on Android
            out = Path(root)
            (out / "video-frames.json").write_text(json.dumps([{"i": 0, "t": 9.0}]))
            rec = {"id": "s"}
            with mock.patch.object(v, "probe_size", return_value=(540, 1200)):
                u.outside_android(out, {"steps": [{"id": "s", "do": "url", "url": "app://x", "scope": leaves}]},
                                  {"video": {"clock": "recorder-timestamps"}}, [rec],
                                  {"width": 1080, "height": 2400, "stable_insets_top_bottom": [0, 0]},
                                  {"s.start": 10.0, "s.end": 12.0}, out / "raw" / "screen.mp4")
            self.assertIn("no 'scope.control' declared", rec["outside"]["unknown"])

    def test_a_found_box_over_a_quarter_is_unknown_on_each_platform(self):
        self.assertIn("when a found box is over a quarter of the app's area", self.text)
        self.assertIn("a box found on the screen that is larger than a quarter of the app's area makes the check "
                      "unknown when the run is analysed", self.text)
        tree = ('<hierarchy><node bounds="[0,0][1080,2400]" clickable="false">'
                '<node bounds="[0,100][1080,1300]" clickable="true" text="x"/></node></hierarchy>')
        self.assertEqual(u.clickable_box(tree, [0, 100, 1080, 1300], u.CONTROL_AREA_MAX * 1080 * 2400, {"text": "x"}),
                         (None, u.CONTROL_TOO_LARGE))
        got, check = t111.sim_outside([0.0, 100.0, 400.0, t111.QUARTER_PT + 1.0])
        self.assertIn(u.REHEARSAL_TOO_LARGE, got["unknown"])
        check.assert_not_called()
        # and where an Android run is analysed: a quarter of the app's own area, the screen less its bars
        got, check = t111.android_outside(t111.tree_with(590), t111.LABEL, {"text": "x"})
        self.assertIn(u.CONTROL_TOO_LARGE, got["unknown"])
        check.assert_not_called()
        self.assertIsNone(t111.android_outside(t111.tree_with(555), t111.LABEL, {"text": "x"})[0]["unknown"])

    def test_what_the_check_needs_of_a_run(self):
        self.assertIn("a recording that can be read and is aligned with the step, a frame before the input, the size "
                      "of the system bars, the window tree of the lookup", self.text)
        whole = (t111.tree_with(300), t111.LABEL, {"text": "x"})
        self.assertIsNone(t111.android_outside(*whole)[0]["unknown"])                 # the control: all of it there
        for missing, said in (({"unreadable": True}, "the recording could not be read"),
                              ({"clock": "matched-to-platform-frames"}, "not aligned with the step marks"),
                              ({"times": (10.03, 10.5)}, "no recorded frame lies before the input"),
                              ({"insets": None}, "no system-bar insets")):
            self.assertIn(said, t111.android_outside(*whole, **missing)[0]["unknown"], missing)
        self.assertIn("no window tree of the lookup",
                      t111.android_outside(None, t111.LABEL, {"text": "x"})[0]["unknown"])

    def test_an_android_run_with_no_recording_holds_no_outside_check(self):
        self.assertIn("(An Android run with no usable recording at all holds no outside check: the table's last row.)",
                      self.text)
        import test_analysis as ta
        with tempfile.TemporaryDirectory() as root:
            scn = copy.deepcopy(ta.SCN)
            scn["steps"][1]["scope"] = {"control": [0.1, 0.1, 0.2, 0.2], "may_change": []}
            cap = ta.Capture(root, scn=scn, video=True)                               # a capture whose screen.mp4 is missing
            with mock.patch.object(u, "outside_android") as analysed:
                u.analyze_run(cap.dir, scn)
            analysed.assert_not_called()
            run = json.loads((cap.dir / "run.json").read_text())
            self.assertTrue(run.get("video_missing"))
            self.assertFalse(any("outside" in step for step in run["steps"]))
            # and one whose recording is there and cannot be used
            (cap.dir / "raw" / "screen.mp4").write_bytes(b"x")
            (cap.dir / "raw" / "sr-exit.txt").write_text("0\n")
            with mock.patch.object(v, "analyze", side_effect=v.UnusableRecording("no frame can be placed")), \
                    mock.patch.object(u, "outside_android") as analysed:
                u.analyze_run(cap.dir, scn)
            analysed.assert_not_called()
            run = json.loads((cap.dir / "run.json").read_text())
            self.assertIn("no frame can be placed", run.get("video_error") or "")
            self.assertFalse(any("outside" in step for step in run["steps"]))

    def test_a_change_under_the_minimum_group_is_not_seen(self):
        self.assertIn("a change outside smaller than the film's minimum group is not seen", self.text)
        least = v.film_min_group(t100.W, t100.H)
        self.assertEqual((t100.W, t100.H, least), (1080, 2400, 78))           # the number the skill gives for a film
        self.assertIn("reaches the minimum (78 px at 1080 x 2400)", SKILL)
        base = t100.screen()
        under = t100.paint(base, (300, 1500, 300 + least // 9, 1509), 60, halo=False)       # 9 rows, just under
        over = t100.paint(base, (300, 1500, 300 + least // 9 + 1, 1509), 60, halo=False)    # one column more
        self.assertLess((least // 9) * 9, least)
        self.assertGreaterEqual((least // 9 + 1) * 9, least)
        self.assertFalse(any(t100.check([base, under], [30.0])["fails"].values()))
        self.assertTrue(t100.check([base, over], [30.0])["fails"]["still_there"])

    def test_a_declared_box_is_not_capped_and_a_large_one_gets_the_gates_note(self):
        self.assertIn("A declared box is taken at any size", self.text)
        self.assertIn("The gate adds a note for a judged box over 25.5 % of the app's area: a large declared one, or "
                      "one that a version before 0.11.1 found on a simulator run nobody has analysed since", self.text)
        whole = dict(STEP, scope={"control": [0.0, 0.0, 1.0, 1.0], "may_change": []})
        u.validate_scenario({"name": "x", "package": "com.example.app", "steps": [whole]})
        record = dict(t100.outside(), box=[0.0, 0.0, 1.0, 1.0])
        old = dict(t100.outside(), box=[0.0, 0.1, 1.0, 0.7], box_source="the rehearsal's match")
        self.assertTrue(any("the control's box (the rehearsal's match) covers 60 %" in n
                            for n in gate_messages(STEP, {"outside": old})[1]))
        _, notes = gate_messages(whole, {"outside": record})
        self.assertTrue(any("the control's box (declared) covers 100 % of the app's area" in n
                            and "no change inside it is judged" in n for n in notes), notes)

    def test_the_rest_before_the_input_is_checked_on_android_only(self):
        self.assertIn("when (on Android) the screen still changed outside the control and the declared regions",
                      self.text)
        self.assertIn("Put a rest before a step with `scope`", self.text)
        self.assertIn("put a rest before this step", u.NOT_AT_REST_REMEDY)
        self.assertIn("prior", inspect.getsource(u.outside_android))
        self.assertNotIn("prior", inspect.getsource(u.outside_sim))
        # run: Android hands the check the frames of that half second (the last one before it, then those in it)
        _, check = t111.android_outside(t111.tree_with(300), t111.LABEL, {"text": "x"})
        self.assertEqual(check.call_args.kwargs["prior"], [0, 1])                     # shown at 9.0 s and 9.9 s; input at 10.0
        _, check = t111.sim_outside([20.0, 300.0, 120.0, 44.0])
        self.assertIsNone(check.call_args.kwargs.get("prior"))                        # the simulator hands it none

    def test_the_sheet_is_where_the_code_writes_it(self):
        self.assertIn("`sheets/outside-<step>.png`", self.text)
        source = inspect.getsource(u.run_outside)
        self.assertIn('out / "sheets" / f"outside-{sid}.png"', source)

    def test_it_points_at_a_passage_the_readme_has(self):
        self.assertIn('lists, under "Limits", what it misses or misreads', self.text)
        self.assertIn("- Limits: the box comes from", section("A change outside the control: `scope`", README_RAW))


class SkillPhoneTest(unittest.TestCase):
    def setUp(self):
        self.raw = section("Recording a cabled iPhone")
        self.text = flat(self.raw)

    @staticmethod
    def status(tracks, audio, code):
        """The status `film.json` gets for a film with those tracks, that count of sound and that exit."""
        with tempfile.TemporaryDirectory() as root:
            film, movie = Path(root) / "film.json", Path(root) / "screen.mov"
            movie.write_bytes(b"x")
            record = {"device": {}}
            summary = json.dumps({"sound_checked": True, "audio_tracks": audio, "tracks": tracks, "seconds_recorded": 1.0})
            with contextlib.redirect_stdout(io.StringIO()):
                try:
                    phone.conclude(record, film, movie, code, summary + "\n", "")
                except phone.PhoneError:
                    pass
            assert movie.exists()                                    # whatever the status, the film is still there
            return record["status"]

    def test_its_commands_are_the_command_lines(self):
        for line in ("ui-probe doctor --phone",
                     'ui-probe phone record --seconds <n> --out <new-dir> --go "<the owner\'s words for this recording>"',
                     '--build "<repository> <revision> <configuration>"',
                     "ui-probe film <new-dir>/screen.mov --windows <file> --out <run-dir> --no-pictures"):
            self.assertIn(line, self.text, line)
        # four required flags and one optional, in the usage text's own notation (an optional one is bracketed)
        self.assertIn("--seconds SECONDS --out OUT --go GO --build BUILD [--device DEVICE]", usage("phone", "record"))
        self.assertIn("--windows WINDOWS --out OUT [--name NAME] [--no-pictures] video", usage("film"))
        self.assertIn("--phone", usage("doctor"))

    def test_its_cap_is_the_codes(self):
        self.assertIn(f"records at most {phone.CAP_S} s", self.text)
        self.assertIn(f"let capSeconds = {phone.CAP_S}.0", (SCRIPTS / "phone_screen.swift").read_text())
        with self.assertRaises(phone.PhoneError):
            phone.check_record(argparse.Namespace(seconds=str(phone.CAP_S + 1), go="go", build="a b c", out="unused"))

    def test_what_the_recorder_connects_and_never_does(self):
        self.assertIn("connects only the phone's picture port (its muxed port when it offers no video port) and never "
                      "its audio port", self.text)
        self.assertIn("sends the phone no input, installs and launches nothing on it", self.text)
        swift = (SCRIPTS / "phone_screen.swift").read_text()
        self.assertEqual(swift.count("AVCaptureConnection("), 1)             # one connection, and it is this one
        self.assertIn("AVCaptureConnection(inputPorts: videoPorts, output: output)", swift)
        self.assertIn("videoPorts = videoOffered.isEmpty ? muxedOffered : videoOffered", swift)
        self.assertEqual(sorted(re.findall(r"^import (\w+)$", swift, flags=re.M)),
                         ["AVFoundation", "CoreMediaIO", "Foundation"])
        self.assertIn("no input, no install, no launch", README)

    def test_macos_only(self):
        self.assertIn("macOS only", self.text)
        with self.assertRaises(phone.PhoneError):
            phone.refuse_other_systems("linux")
        phone.refuse_other_systems("darwin")

    def test_no_notice_nothing_recorded_and_a_hidden_notice_is_not_seen(self):
        self.assertIn("when the notice cannot be posted nothing is recorded", self.text)
        failed = subprocess.CompletedProcess(args=[], returncode=1, stdout="", stderr="")
        with mock.patch.object(phone.subprocess, "run", return_value=failed):
            with self.assertRaises(phone.PhoneError) as refused:
                phone.notify("x")
        self.assertIn("nothing was recorded", str(refused.exception))
        self.assertIn("A notice that Focus or the notification settings hide is not detected", self.text)
        self.assertIn("osascript returning 0 does not prove the notice was shown", README)

    def test_one_phone_is_found_and_more_need_a_name(self):
        self.assertIn("`record` finds the phone itself when one is offered; with more than one, name it with "
                      "`--device <start of its id>`", self.text)
        one = {"id": "AAA-1", "name": "iPhone", "model": "iOS Device"}
        two = {"id": "BBB-2", "name": "iPhone", "model": "iOS Device"}
        self.assertEqual(phone.choose([one], None), one)
        with self.assertRaises(phone.PhoneError):
            phone.choose([one, two], None)
        self.assertEqual(phone.choose([one, two], "BBB"), two)

    def test_the_wait_after_a_listing_is_the_tools_own_words(self):
        self.assertIn("Do not run `ui-probe phone list` just before `record`", self.text)
        self.assertIn("only after up to about half a minute", self.text)
        self.assertIn("only after up to about half a minute", flat(phone.AGAIN))

    def test_only_done_is_a_checked_film_and_a_muxed_port_can_carry_sound(self):
        self.assertIn("Only the status `done` is a film that was checked and holds no sound", self.text)
        self.assertIn("recorded from its muxed port, which can carry sound: such a film fails whenever it holds a "
                      "muxed or an audio track", self.text)
        self.assertIn("fails the run and stays on disk", self.text)       # status() checks the film is still there
        self.assertEqual(self.status(["vide"], 0, 0), "done")
        self.assertEqual(self.status(["vide", "muxx"], 0, 0), phone.EXIT_STATUS[9])      # counted silent: not believed
        self.assertEqual(self.status(["muxx"], 1, 8), phone.EXIT_STATUS[8])
        self.assertEqual(self.status(["vide", "soun"], 1, 8), phone.EXIT_STATUS[8])
        self.assertEqual(self.status(["vide", "soun"], 0, 0), phone.EXIT_STATUS[9])
        self.assertIn("muxx", phone.SOUND_TRACKS)
        self.assertEqual(phone.EXIT_STATUS[8], "failed: the film holds sound")
        self.assertEqual(phone.EXIT_STATUS[9], "failed: the film could not be checked for sound")
        self.assertIn("its muxed ports when it offers no video port", (SCRIPTS / "phone_screen.swift").read_text())
        self.assertIn("The status is `done` only for a film checked and found to hold no sound", README)

    def test_the_tool_deletes_no_film_and_refuses_a_folder_that_holds_anything(self):
        self.assertIn("the tool deletes no film", self.text)
        self.assertIn("ui-probe deletes no film", README)
        self.assertIn("An output folder that holds anything is refused", self.text)
        with tempfile.TemporaryDirectory() as root:
            (Path(root) / "something").write_text("x")
            with self.assertRaises(phone.PhoneError) as refused:
                phone.check_record(argparse.Namespace(seconds="5", go="go", build="a b c", out=root))
            self.assertIn("is not an empty folder", str(refused.exception))

    def test_the_go_and_the_build_are_required_and_written_first(self):
        self.assertIn("both are written to `film.json` before the recording starts", self.text)
        self.assertIn("before the recording starts (the go, the build", README)
        self.assertIn("The Mac posts a notice as the recording begins", self.text)
        source = inspect.getsource(phone._record)                # film.json, then the notice, then the recorder
        self.assertIn('"go": args.go, "build": args.build', source)
        self.assertLess(source.index("create_json(film, record_)"), source.index("notify("))
        self.assertLess(source.index("notify("), source.index("proc.stdin.write("))
        for missing in ({"go": ""}, {"build": "one two"}):
            args = {"seconds": "5", "go": "go", "build": "a b c", "out": "unused", **missing}
            with self.assertRaises(phone.PhoneError):
                phone.check_record(argparse.Namespace(**args))

    def test_the_status_bar_note_is_the_tools(self):
        self.assertIn("The tool prints that the phone's status bar reads 9:41 while the Mac records it", self.text)
        self.assertIn("9:41", phone.STATUS_BAR)
        for prints in (phone.record, phone.list_devices):
            self.assertIn("print(STATUS_BAR", inspect.getsource(prints))

    def test_it_says_nothing_the_tool_does_not_hold(self):
        """The skill may not promise a mode the recorder refuses to have, nor an absolute it cannot keep."""
        for absent in ("--watch", "standing permission is enough", "records sound", "no notice, no recording",
                       "It records the picture only", "never its sound", "sends the phone nothing",
                       "stops after at most"):
            self.assertNotIn(absent, self.text)


class SkillDescriptionTest(unittest.TestCase):
    def test_the_description_names_both(self):
        head = SKILL_RAW.split("---")[1]
        self.assertIn("besides the control it touched", head)
        self.assertIn("a cabled iPhone on its owner's go", head)
        self.assertIn("and macOS for recording a cabled iPhone; needs no changes to the app.", head)
        description = [line for line in head.splitlines() if line.startswith("description: ")]
        self.assertEqual(len(description), 1)
        self.assertLessEqual(len(description[0]), 1024 + len("description: "))


class ReadmeTest(unittest.TestCase):
    def test_it_no_longer_says_that_no_recording_ran(self):
        self.assertNotIn("no recording has run yet", README)
        self.assertNotIn("Unknown until one does", README)

    def test_what_the_recordings_showed_is_the_records(self):
        """Each figure of the README's sentence, beside the row of PROVENANCE it rests on."""
        for said, row in (("listed it in 0.8 s", "found the phone in 0.8 s"),
                          ("began recording about 3 s after the command", "recording began about 3 s after the command"),
                          ("recorded 19.93 s", "ran 19.93 s"),
                          ("(`vide`, `soun`, `clcp`, `mobj`)", "ports offered `vide`, `soun`, `clcp`, `mobj`, connected `video`"),
                          ("one picture track (1206 x 2622, about 60 frames a second)", "h264, 1206 x 2622, about 60 frames a second"),
                          ("and no sound", "`audio_tracks` 0"),
                          ("on the same Mac and iPhone", "the same Mac and the same iPhone as the first run"),
                          ("for the whole 60 s it may wait", "for the whole 60 s it may wait for its line")):
            self.assertIn(said, README, said)
            self.assertIn(row, PROVENANCE, row)
        for phrase in ("it showed why the handover above is needed",
                       "whether the phone was unlocked during it was not recorded",
                       "Still unknown: whether a locked phone offers its screen"):
            self.assertIn(phrase, README, phrase)
        self.assertIn("the phone offers no picture port", README)
        self.assertIn("the phone offers no picture port", (SCRIPTS / "phone_screen.swift").read_text())

    def test_the_box_and_the_table_say_what_0111_changed(self):
        scope = flat(section("A change outside the control: `scope`", README_RAW))
        for phrase in (u.REHEARSAL_TOO_LARGE, "A declared `control` is not capped",
                       "the gate adds a note when the box a judged step used covers more than 25.5 % of the app's area",
                       "(`ui-probe analyze`, or `ui-probe sheet`, which analyses too)",
                       "for a box a rehearsal found it says to analyse the run again",
                       "for a box less than a pixel wide or high in the recording, whatever its source",
                       "No change inside a control's box is judged, and the box's content is what the control's move "
                       "is judged by", "that cap applies when a run is analysed",
                       "(An Android example. On the iOS Simulator a measured run never types, and a field that has "
                       "had focus changes the app for the rest of its life.)",
                       "with no live run yet"):
            self.assertIn(phrase, scope, phrase)
        self.assertIn("or the run holds no outside check for the step", README)


class VersionTest(unittest.TestCase):
    def test_version(self):
        self.assertIn("## 0.11.1", (PLUGIN / "CHANGELOG.md").read_text())
        self.assertIn("### Validation, 0.11.1", (PLUGIN / "PROVENANCE.md").read_text())
        self.assertIn("ui-probe 0.11.1", (PLUGIN.parent.parent / "CHANGELOG.md").read_text())
        # the plugin's own version only; the marketplace's is never pinned here
        self.assertEqual(u.VERSION, "0.11.1")
        self.assertEqual(json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())["version"], "0.11.1")


if __name__ == "__main__":
    unittest.main()
