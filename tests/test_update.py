"""Test funzionali dell'updater Davis Weather Collector."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]
UPDATE_SCRIPT = PROJECT_DIR / "update.sh"


class TestDavisUpdater(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

        source = UPDATE_SCRIPT.read_text()
        marker = '\nmain "$@"'
        self.assertIn(marker, source)

        # Carica le funzioni senza eseguire il dispatch dell'updater.
        self.script = self.root / "update-test.sh"
        self.script.write_text(source.rsplit(marker, 1)[0] + "\n")

        self.bin_dir = self.root / "bin"
        self.bin_dir.mkdir()

        # Simula install senza cambiare proprietario: i test non richiedono root.
        install_mock = self.bin_dir / "install"
        install_mock.write_text("""#!/bin/bash
args=()
while (($#)); do
    case "$1" in
        -o|-g)
            shift 2
            ;;
        *)
            args+=("$1")
            shift
            ;;
    esac
done
exec /usr/bin/install "${args[@]}"
""")
        install_mock.chmod(0o755)

        self.app_dir = self.root / "app"
        self.app_dir.mkdir()
        (self.app_dir / "version.txt").write_text("precedente")

        self.staged_app = self.root / "staged-app"
        self.staged_app.mkdir()
        (self.staged_app / "version.txt").write_text("nuova")

        self.unit_file = self.root / "davis.service"
        self.unit_file.write_text(
            "[Service]\n"
            "WorkingDirectory=/opt/precedente\n"
            "ExecStart=/opt/precedente/.venv/bin/python\n"
        )

        self.staged_unit = self.root / "staged.service"
        self.staged_unit.write_text(
            "[Service]\n"
            "WorkingDirectory=/opt/nuova\n"
            "ExecStart=/opt/nuova/.venv/bin/python\n"
        )

        self.updater_file = self.root / "davis-weather-collector"
        self.updater_file.write_text("updater precedente\n")
        self.updater_file.chmod(0o755)

        self.staged_updater = self.root / "staged-updater"
        self.staged_updater.write_text("updater nuovo\n")
        self.staged_updater.chmod(0o755)

        self.work_dir = self.root / "work"
        self.work_dir.mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def configure_environment(self):
        env = os.environ.copy()
        env.update({
            "DWC_APP_DIR": str(self.app_dir),
            "DWC_SYSTEMD_UNIT_FILE": str(self.unit_file),
            "DWC_UPDATER_FILE": str(self.updater_file),
            "DWC_BACKUP_DIR": str(self.root / "backups"),
            "DWC_UPDATE_DIR": str(self.root / "updates"),
            "PATH": f"{self.bin_dir}:{env['PATH']}",
        })
        return env

    def install_systemctl(self, content):
        command = self.bin_dir / "systemctl"
        command.write_text("#!/bin/bash\n" + content)
        command.chmod(0o755)

    def run_activation(self, was_active):
        return subprocess.run(
            [
                "bash",
                "-c",
                'source "$1"; shift; activate_staged_application "$@"',
                "_",
                str(self.script),
                str(self.staged_app),
                str(self.staged_unit),
                str(self.work_dir),
                str(was_active),
                str(self.staged_updater),
            ],
            env=self.configure_environment(),
            capture_output=True,
            text=True,
            timeout=45,
        )

    def test_successful_update_with_active_service(self):
        self.install_systemctl("exit 0\n")

        result = self.run_activation(1)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            (self.app_dir / "version.txt").read_text(),
            "nuova",
        )
        self.assertEqual(
            self.updater_file.read_text(),
            "updater nuovo\n",
        )
        self.assertIn(
            "WorkingDirectory=/opt/nuova",
            self.unit_file.read_text(),
        )
        self.assertIn(
            "Nuovo updater installato correttamente.",
            result.stdout,
        )

    def test_successful_update_with_stopped_service(self):
        self.install_systemctl("exit 0\n")

        result = self.run_activation(0)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            (self.app_dir / "version.txt").read_text(),
            "nuova",
        )
        self.assertEqual(
            self.updater_file.read_text(),
            "updater nuovo\n",
        )
        self.assertIn(
            "Il servizio era fermo",
            result.stdout,
        )

    def test_failed_start_restores_previous_version(self):
        count_file = self.root / "start-count"

        self.install_systemctl(
            f"""
if [[ "$1" == "start" ]]; then
    count=0
    [[ -f "{count_file}" ]] && count=$(cat "{count_file}")
    count=$((count + 1))
    printf '%s' "$count" > "{count_file}"

    # Il primo avvio fallisce; quello del rollback riesce.
    [[ "$count" -eq 1 ]] && exit 1
fi

exit 0
"""
        )

        result = self.run_activation(1)

        self.assertNotEqual(result.returncode, 0)

        self.assertTrue(self.app_dir.is_dir())
        self.assertEqual(
            (self.app_dir / "version.txt").read_text(),
            "precedente",
        )
        self.assertEqual(
            self.updater_file.read_text(),
            "updater precedente\n",
        )
        self.assertIn(
            "WorkingDirectory=/opt/precedente",
            self.unit_file.read_text(),
            f"OUTPUT TRANSAZIONE:\n{result.stdout}\n{result.stderr}",
        )
        self.assertIn(
            "Rollback automatico completato",
            result.stdout,
        )

        self.assertFalse(
            list(self.root.glob("app.failed-*")),
        )


if __name__ == "__main__":
    unittest.main()
