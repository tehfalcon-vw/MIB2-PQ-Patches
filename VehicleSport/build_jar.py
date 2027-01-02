"""Build J9 Foundation 1.1 compatible mst2-pq-sport.jar (Bundle 57)."""
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
LEGACY_DIR = HERE.parent / "LegacyCAN"
sys.path.insert(0, str(LEGACY_DIR))
from build_package import strip_stack_map_tables

JAVAC = "/opt/homebrew/opt/openjdk@21/bin/javac"


def build_jar(out_jar: Path) -> None:
    out_jar.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        stubs = td_path / "stubs"
        classes = td_path / "classes"
        stubs.mkdir()
        classes.mkdir()
        osgi = stubs / "org/osgi/framework"
        osgi.mkdir(parents=True)
        (osgi / "BundleContext.java").write_text("package org.osgi.framework; public interface BundleContext {}\n")
        (osgi / "BundleActivator.java").write_text(
            "package org.osgi.framework; public interface BundleActivator {"
            " void start(BundleContext c) throws Exception;"
            " void stop(BundleContext c) throws Exception; }\n"
        )
        srcs = sorted((HERE / "java").glob("*.java"))
        cmd = [
            JAVAC, "-source", "1.8", "-target", "1.8", "-g:none",
            "-sourcepath", str(stubs),
            "-d", str(classes),
            *[str(s) for s in srcs],
        ]
        subprocess.run(cmd, check=True)

        with zipfile.ZipFile(out_jar, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("META-INF/MANIFEST.MF", "Manifest-Version: 1.0\nCreated-By: MIB2-PQ-Patches\n")
            for cf in sorted(classes.rglob("*.class")):
                rel = cf.relative_to(classes).as_posix()
                if rel.startswith("org/osgi/"):
                    continue
                raw = strip_stack_map_tables(cf.read_bytes())
                zf.writestr(rel, raw)
    print(f"PASS built {out_jar} ({out_jar.stat().st_size} bytes)")


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "build/mst2-pq-sport.jar"
    build_jar(out)
