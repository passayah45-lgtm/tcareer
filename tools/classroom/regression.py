"""Run the local classroom acceptance gate. Never operates on personal QA lessons."""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys
import time
from uuid import UUID, uuid4

root = Path(__file__).resolve().parents[2]
front = root / "frontend"
env = {**os.environ, "TCAREER_LOCAL_QA_CLOCK": "1", "NEXT_PUBLIC_API_URL": "/api/v1"}
scratch = Path("D:/T-Career-Development/classroom-qa-temp")
if scratch.is_dir():
    env.update(TEMP=str(scratch),TMP=str(scratch),TMPDIR=str(scratch))
local = [sys.executable, str(root / "tools/classroom/local.py")]


def run(args, cwd=root):
    subprocess.run(args, cwd=cwd, env=env, check=True)


def fixture(action, pair):
    line = subprocess.check_output(local + [action, pair], cwd=root, env=env, text=True)
    return str(UUID(line.split("lesson: ")[1].split()[0]))


@contextmanager
def verification_window():
    # Keep the machine awake across setup, browser transitions and teardown.
    # Do not change power plans or defeat an explicit user suspend.
    if os.name != "nt":
        yield
        return
    import ctypes
    awake = ctypes.windll.kernel32.SetThreadExecutionState
    awake.argtypes = [ctypes.c_uint]
    awake.restype = ctypes.c_uint
    previous = awake(0x80000003)
    if not previous:
        raise RuntimeError("Windows could not keep the test host awake.")
    try:
        yield
    finally:
        if not awake(previous | 0x80000000):
            raise RuntimeError("Could not restore the test thread's power request")


def chrome(mode, width, pair, booking):
    run(["node", "frontend/tests/classroom-live.mjs", booking, str(width), pair, mode])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["all","checks","reaction-delivery","activities","grammar-choices","interactions","media-chat","save-recovery","presence","materials","canvas","move","end","extensions","studio","pages","permissions","page-tools","screen-share","clock"], default="all", nargs="?")
    parser.add_argument("--owner-window", action="store_true",
                        help="Check the existing preview and keep Windows awake for up to 45 minutes. No fixtures.")
    args = parser.parse_args()
    if args.owner_window and args.stage != "all":
        parser.error("Use --owner-window by itself")
    run(["node","frontend/tests/classroom-preflight.mjs"])
    if args.owner_window:
        print("Owner session: keep this terminal open. Ctrl+C ends the power request.", flush=True)
        try:
            time.sleep(45 * 60)
        except KeyboardInterrupt:
            pass
        return
    stages = ["checks","reaction-delivery","activities","grammar-choices","interactions","media-chat","save-recovery","pages","permissions","page-tools","screen-share","clock","studio","extensions","presence","materials","canvas","move","end"] if args.stage=="all" else [args.stage]
    for stage in stages:
        # Multiple group names use identical fixture prefixes.
        tag = uuid4().hex[:8]
        if stage=="checks":
            run(local+["test", *["apps/profiles/test_"+s+".py" for s in
                ["classroom","notebook","preparation","lesson_management","trial_booking","english_chat","lesson_extensions","classroom_chat","lesson_files","classroom_signals_video","activity_content","classroom_activities","attendance","postlesson","lesson_homework","learning_progress","batch2_learning","english_education"]],
                "apps/courses/tests/test_excel_certificate_safety.py",
                "../tools/classroom/qa_clock/test_review.py","../tools/classroom/qa_clock/test_commercial.py","--tb=short"])
            for cmd in [["check"],["makemigrations","--check","--dry-run"],["migrate","--check"]]:
                run(local+["django",*cmd])
            run(["node","--test","tests/teaching-page.mjs","../tools/classroom/presenter.test.mjs"], front)
            for cmd in ["type-check","lint","build"]:
                run(["npm.cmd","run",cmd], front)
            if args.stage=="all":
                run(["powershell","-NoProfile","-File","tools/classroom/start-review-ui.ps1"])
        elif stage=="save-recovery":
            pair="qa-movesuite"+tag+"r"
            run(local+["demo",pair])
            chrome(stage,1280,pair,fixture("review-demo",pair))
            for case,width in [("learner-ink",1280),("learner-text",1280),("learner-text",390)]:
                extra="qa-movesuite"+uuid4().hex[:8]+"ink"
                run(local+["demo",extra])
                chrome(case,width,extra,fixture("review-demo",extra))
        elif stage in ("reaction-delivery","activities","grammar-choices","interactions","media-chat"):
            for width in (1280,820,390):
                suffix="g" if stage=="grammar-choices" else "f"
                pair="qa-movesuite"+tag+suffix+str(width)
                run(local+["demo",pair])
                chrome(stage,width,pair,fixture("review-demo",pair))
        elif stage=="clock":
            pair="qa-suite"+tag+"clock"
            run(local+["qa-pair",pair])
            chrome("normal-reminders",390,pair,fixture("review-demo",pair))
            # This pair used only live media. Neither participant opened a report.
            # The local background adapter must have finalized the booking itself.
            run(local+["django","qa_verify_automatic_attendance",pair])
        elif stage in ("presence","canvas","materials","studio","pages","permissions","page-tools","screen-share"):
            for width in ((1280,820,390) if stage in ("studio","pages","permissions","screen-share") else (1280,390)):
                # A future nominal slot permits the cancellation path without changing policy.
                cancellable = stage in ("pages","permissions","screen-share") or (stage=="materials" and width==390)
                pair = ("qa-movesuite" if cancellable else "qa-suite")+tag+stage[0]+str(width)
                run(local+["demo" if cancellable else "qa-pair",pair])
                booking=fixture("review-demo",pair)
                chrome(("materials-cancel" if cancellable else "materials-recovery") if stage=="materials" else stage,width,pair,booking)
        elif stage=="move":
            pair="qa-movesuite"+tag+"m"
            run(local+["demo",pair])
            chrome("move",1280,pair,fixture("review-demo",pair))
        elif stage=="extensions":
            for case,width in [("teacher-accept",1280),("learner-accept",390),("decline",390),("conflict",1280),("expire",390),("closure",1280)]:
                if case=="closure":
                    pair="qa-endsuite"+tag+"ext"
                    booking=fixture("demo",pair)
                else:
                    pair="qa-suite"+tag+case[0]
                    run(local+["qa-pair",pair])
                    line=subprocess.check_output(local+["extension-demo",pair,case],cwd=root,env=env,text=True)
                    booking=str(UUID(line.split("lesson: ")[1].split()[0]))
                chrome("extension-"+case,width,pair,booking)
        else:
            pair="qa-endsuite"+tag
            booking=fixture("demo",pair)
            chrome("dashboard-end",390,pair,booking)
            run(["node","frontend/tests/preparation-review.mjs",pair,booking])


if __name__=="__main__":
    with verification_window():
        main()
