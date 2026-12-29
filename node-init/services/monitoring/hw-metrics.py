#!/usr/bin/env python3
"""Export hardware and disk readings for node-exporter's textfile collector.

Usage: hw-metrics.py hardware|disks [--output-dir DIR]

Each reading is only exported on machines that have it: Raspberry Pi firmware,
Sony VAIO fan, Intel CPU power, SATA/USB/NVMe disks. Without --output-dir the
metrics are printed, which is handy for testing. Must run as root.
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys

SONY = "/sys/devices/platform/sony-laptop"
PSTATE = "/sys/devices/system/cpu/intel_pstate"
PI_POWER_LIMIT = "/proc/device-tree/chosen/power/max_current"

THROTTLE_BITS = {
    0: "under_voltage",
    1: "frequency_capped",
    2: "throttled",
    3: "soft_temperature_limit",
}

HELP = {
    "host_collector_success": "1 if the reading was collected, 0 if it failed.",
    "host_throttled": "Raspberry Pi throttling flags, now and since boot.",
    "host_cpu_clock_hertz": "CPU clock measured by the Raspberry Pi firmware.",
    "host_cpu_core_volts": "CPU core voltage.",
    "host_pmic_temp_celsius": "Power management chip temperature.",
    "host_power_rail_volts": "Raspberry Pi 5 power rail voltage.",
    "host_power_rail_amps": "Raspberry Pi 5 power rail current, without USB and 5V devices.",
    "host_power_supply_limit_amps": "Power supply current limit detected at boot.",
    "host_firmware_info": "Raspberry Pi firmware version.",
    "host_fan_level": "Sony fan speed, raw value without a documented unit.",
    "host_fan_forced": "1 if the Sony fan is forced to high speed.",
    "host_fan_profile": "Active Sony fan profile.",
    "host_cpu_turbo_enabled": "1 if Intel turbo is allowed.",
    "host_cpu_energy_joules_total": "Energy used by the CPU package and its parts.",
    "host_disk_info": "Disk model, serial and firmware.",
    "host_disk_standby": "1 if the disk was asleep and was not read.",
    "host_disk_smart_passed": "1 if the SMART overall health check passed.",
    "host_disk_temp_celsius": "Disk temperature.",
    "host_disk_power_on_seconds": "Total time powered on.",
    "host_disk_reallocated_sectors": "Bad sectors replaced with spare ones.",
    "host_disk_reallocated_events": "Attempts to replace bad sectors.",
    "host_disk_pending_sectors": "Unstable sectors waiting to be replaced.",
    "host_disk_uncorrectable_sectors": "Sectors that could not be read or corrected.",
    "host_disk_media_errors": "NVMe unrecovered data errors.",
    "host_disk_critical_warning": "NVMe critical warning bits, 0 is healthy.",
    "host_disk_spare_percent": "Spare blocks left.",
    "host_disk_used_percent": "Rated write endurance used.",
    "host_disk_crc_errors": "Cable or USB adapter transfer errors.",
    "host_disk_unsafe_shutdowns": "Power losses without a clean shutdown.",
    "host_disk_load_cycles": "Hard drive head parking cycles.",
}

# SMART attribute id -> metric, taken from the raw value
ATA_ATTRIBUTES = {
    5: "host_disk_reallocated_sectors",
    192: "host_disk_unsafe_shutdowns",
    193: "host_disk_load_cycles",
    196: "host_disk_reallocated_events",
    197: "host_disk_pending_sectors",
    198: "host_disk_uncorrectable_sectors",
    199: "host_disk_crc_errors",
}

NVME_FIELDS = {
    "critical_warning": "host_disk_critical_warning",
    "media_errors": "host_disk_media_errors",
    "available_spare": "host_disk_spare_percent",
    "percentage_used": "host_disk_used_percent",
    "unsafe_shutdowns": "host_disk_unsafe_shutdowns",
}

samples = {}


def add(name, value, **labels):
    text = ",".join(
        '{}="{}"'.format(k, str(v).replace("\\", r"\\").replace('"', r"\"").replace("\n", " "))
        for k, v in labels.items()
    )
    samples.setdefault(name, []).append(f"{name}{{{text}}} {value}" if text else f"{name} {value}")


def log_error(message):
    # <3> marks the line as an error in the systemd journal
    print(f"<3>{message}", file=sys.stderr)


def collect(name, function, *args):
    """Run one reading, so that a failure does not stop the others."""
    try:
        function(*args)
        add("host_collector_success", 1, reading=name)
    except Exception as error:  # reported as a metric and in the journal
        log_error(f"{name}: {error!r}")
        add("host_collector_success", 0, reading=name)


def read(path):
    with open(path, encoding="ascii") as file:
        return file.read().strip()


def vcgencmd(*args):
    result = subprocess.run(
        ["vcgencmd", *args], capture_output=True, text=True, timeout=5, check=True
    )
    if "error=" in result.stdout:
        raise RuntimeError(f"vcgencmd {' '.join(args)}: {result.stdout.strip()}")
    return result.stdout.strip()


def number(text):
    """vcgencmd prints name=value with a unit, such as temp=50.3'C."""
    return float(re.search(r"=([0-9.]+)", text).group(1))


# --- Raspberry Pi -----------------------------------------------------------


def pi_throttled():
    flags = int(vcgencmd("get_throttled").split("=")[1], 16)
    for bit, reason in THROTTLE_BITS.items():
        add("host_throttled", flags >> bit & 1, reason=reason, when="now")
        add("host_throttled", flags >> bit + 16 & 1, reason=reason, when="since_boot")


def pi_clock_and_voltage():
    add("host_cpu_clock_hertz", int(number(vcgencmd("measure_clock", "arm"))))
    add("host_cpu_core_volts", number(vcgencmd("measure_volts", "core")))


def pi_pmic_temperature():
    add("host_pmic_temp_celsius", number(vcgencmd("measure_temp", "pmic")))


def pi_power_rails():
    # Lines look like: "EXT5V_V volt(24)=5.02768000V"
    rails = re.findall(r"(\w+)_([AV]) \w+\(\d+\)=([0-9.]+)", vcgencmd("pmic_read_adc"))
    if not rails:
        raise RuntimeError("no power rails found")
    for rail, unit, value in rails:
        add("host_power_rail_amps" if unit == "A" else "host_power_rail_volts",
            float(value), rail=rail)


def pi_power_supply_limit():
    with open(PI_POWER_LIMIT, "rb") as file:
        add("host_power_supply_limit_amps", int.from_bytes(file.read(4), "big") / 1000)


def pi_firmware():
    lines = vcgencmd("version").splitlines()
    add("host_firmware_info", 1, built=lines[0].strip(), version=lines[-1].split()[1])


# --- Intel and Sony ---------------------------------------------------------


def sony_fan():
    add("host_fan_level", int(read(f"{SONY}/fanspeed")))
    add("host_fan_forced", int(read(f"{SONY}/fan_forced")))
    active = read(f"{SONY}/thermal_control")
    for profile in read(f"{SONY}/thermal_profiles").split():
        add("host_fan_profile", int(profile == active), profile=profile)


def intel_turbo():
    add("host_cpu_turbo_enabled", 1 - int(read(f"{PSTATE}/no_turbo")))


def intel_energy(zones):
    for zone in zones:
        add("host_cpu_energy_joules_total", int(read(f"{zone}/energy_uj")) / 1e6,
            domain=read(f"{zone}/name"))


def collect_hardware():
    if shutil.which("vcgencmd") and os.path.exists("/dev/vcio"):
        collect("pi_throttled", pi_throttled)
        collect("pi_clock_and_voltage", pi_clock_and_voltage)
        collect("pi_pmic_temperature", pi_pmic_temperature)
        collect("pi_firmware", pi_firmware)
        if os.path.exists(PI_POWER_LIMIT):  # Raspberry Pi 5 only
            collect("pi_power_supply_limit", pi_power_supply_limit)
            collect("pi_power_rails", pi_power_rails)
    if os.path.exists(f"{SONY}/fanspeed"):
        collect("sony_fan", sony_fan)
    if os.path.exists(f"{PSTATE}/no_turbo"):
        collect("intel_turbo", intel_turbo)
    zones = sorted(glob.glob("/sys/class/powercap/intel-rapl:*"))
    if zones:
        collect("intel_energy", intel_energy, zones)


# --- Disks ------------------------------------------------------------------


def ata_attributes(data, labels):
    table = {row["id"]: row for row in data["ata_smart_attributes"]["table"]}
    for attribute, metric in ATA_ATTRIBUTES.items():
        if attribute in table:
            add(metric, table[attribute]["raw"]["value"], **labels)
    # The meaning of 169 and the raw value of 232 are vendor specific. On these
    # SSDs 169 is the life left: it matches the average erase count (167)
    # divided by the rated maximum (168).
    if data["model_name"] == "SSD 240GB":
        if 232 in table:
            add("host_disk_spare_percent", table[232]["raw"]["value"], **labels)
        if 169 in table:
            add("host_disk_used_percent", 100 - table[169]["raw"]["value"], **labels)


def disk(name, transport):
    command = ["smartctl", "--json", "-n", "standby,3", "-i", "-H", "-A"]
    if transport == "usb":
        command += ["-d", "sat"]
    result = subprocess.run(
        [*command, f"/dev/{name}"], capture_output=True, text=True, timeout=30, check=False
    )
    if result.returncode == 3:  # the status requested above for a sleeping disk
        add("host_disk_standby", 1, device=name)
        return
    # Other exit codes can also mean "disk has errors", so check the data instead
    data = json.loads(result.stdout)
    if "model_name" not in data:
        messages = [m["string"] for m in data["smartctl"].get("messages", [])]
        raise RuntimeError(f"smartctl exit code {result.returncode}: {messages}")

    labels = {"device": name, "model": data["model_name"]}
    add("host_disk_standby", 0, device=name)
    add("host_disk_info", 1, **labels, serial=data.get("serial_number", ""),
        firmware=data.get("firmware_version", ""), transport=transport)
    if "smart_status" in data:
        add("host_disk_smart_passed", int(data["smart_status"]["passed"]), **labels)
    if "temperature" in data:
        add("host_disk_temp_celsius", data["temperature"]["current"], **labels)
    if "power_on_time" in data:
        add("host_disk_power_on_seconds", data["power_on_time"]["hours"] * 3600, **labels)
    if "nvme_smart_health_information_log" in data:
        health = data["nvme_smart_health_information_log"]
        for field, metric in NVME_FIELDS.items():
            add(metric, health[field], **labels)
    else:
        ata_attributes(data, labels)


def collect_disks():
    output = subprocess.run(
        ["lsblk", "--json", "--nodeps", "--output", "NAME,TYPE,TRAN"],
        capture_output=True, text=True, timeout=10, check=True,
    ).stdout
    for device in json.loads(output)["blockdevices"]:
        # Network disks (Ceph rbd, nbd) have no transport
        if device["type"] == "disk" and device["tran"] in ("sata", "usb", "nvme"):
            collect(f"disk_{device['name']}", disk, device["name"], device["tran"])


# --- Output -----------------------------------------------------------------


def render():
    lines = []
    for name, rows in samples.items():
        kind = "counter" if name.endswith("_total") else "gauge"
        lines += [f"# HELP {name} {HELP[name]}", f"# TYPE {name} {kind}", *rows]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Export hardware metrics")
    parser.add_argument("group", choices=["hardware", "disks"])
    parser.add_argument("--output-dir")
    args = parser.parse_args()

    collect_hardware() if args.group == "hardware" else collect_disks()

    if not args.output_dir:
        print(render(), end="")
        return
    # Rename at the end, so node-exporter never reads a half-written file
    target = os.path.join(args.output_dir, f"{args.group}.prom")
    with open(f"{target}.tmp", "w", encoding="utf-8") as file:
        file.write(render())
        os.fchmod(file.fileno(), 0o644)  # node-exporter does not run as root
    os.replace(f"{target}.tmp", target)


if __name__ == "__main__":
    main()
