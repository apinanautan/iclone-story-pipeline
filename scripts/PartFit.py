"""Independent PartFit tool. Reads the registered AC9 handoff; does not run AC9."""
import argparse
import json
import subprocess
try:
    from . import AC9, ac9_partfit_contact as partfit
except ImportError:
    import AC9
    import ac9_partfit_contact as partfit


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--label",help="Exact active AC9 Preview round")
    p.add_argument("--check",action="store_true",help="Check the local PartFit runtime only")
    a=p.parse_args()
    if a.check:
        partfit.runtime()
        print(json.dumps({"local_runtime":"found","commit":partfit.PIN,"native_jobs":0}))
        return 0
    job=AC9.current()
    if not a.label or a.label!=job.get("label"):
        p.error("Give the exact active AC9 Preview label; use --check without a scene")
    AC9.dispatch(["next"],job)
    partfit.run(job,mandatory=True)
    return 0


if __name__=="__main__":
    try:raise SystemExit(main())
    except (OSError,ValueError,subprocess.SubprocessError) as exc:raise SystemExit("PartFit: "+str(exc))
