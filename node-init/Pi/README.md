## Hardware

**CPUs**:

- (Pi5)**Cortex-A76 (BCM2712, 2.4 GHz):** NEON, CRC32, KVM, HEVC decode (4Kp60), dot product, half-precision float, LSE atomics, AES/GCM, SHA-1, SHA-256
- (Pi4)**Cortex-A72 (BCM2711, 1.8 GHz):** NEON, CRC32, KVM, HEVC decode (4Kp60), H.264 decode (1080p60), H.264 encode (1080p30)

**RAM**:

- (Pi5)**LPDDR4X-4267 (8 GB, 32-bit):** ~17 GB/s peak, soldered, not upgradable
- (Pi4)**LPDDR4-3200 (8 GB, 32-bit):** ~12.8 GB/s peak, soldered, not upgradable

**USB controllers**:

- (Pi5)**RP1 I/O chip (`1de4:0001`, PCIe 2.0 x4):** 2× USB 3.0, 2× USB 2.0, two separate xHCI controllers, so each USB 3.0 port gets its own 5 Gb/s
- (Pi4)**VIA VL805 (`1106:3483`, PCIe 2.0 x1):** 2× USB 3.0, 2× USB 2.0, one xHCI controller, all ports share the one x1 link (~4 Gb/s)

**Ethernet**:

- (Pi5)**Cadence GEM in RP1 (`macb`, Broadcom BCM54213PE PHY):** 1 Gb/s, checksum offload, scatter-gather, TSO, jumbo frames (MTU up to 10222), PTP hardware timestamps, Wake-on-LAN
- (Pi4)**Broadcom GENET v5 in BCM2711 (`bcmgenet`, Broadcom BCM54213PE PHY):** 1 Gb/s, checksum offload, scatter-gather

**USB-SATA controllers**:

- (malinka2)**Realtek RTL9201 (`0bda:9201`, USB 3.0, 5 Gb/s):** `uas`, TRIM works out of the box
- (malinka3)**JMicron (`152d:0576`, USB 3.0, 5 Gb/s):** `uas`, (reports the SSD as HDD and hides TRIM, fixed by [99-malinka3-ssd.rules](alma/99-malinka3-ssd.rules))
- (malinka3)**HitachiGST Touro Mobile Pro enclosure (`4971:1012`):** `usb-storage`
- (not connected)**Other World Computing PA023U3 adapter cable (`7825:a2a4`):** problematic with `uas`, switch it off with `usb-storage.quirks=7825:a2a4:u`, see [usb3-sata issue](#usb3-sata-issue)

**NVMe HAT**:

- (malinka1)**Waveshare PCIe TO 2-CH M.2 HAT+ B (ASMedia ASM1182e `1b21:1182`, PCIe 2.0 x1):** 2 M.2 slots, both share the one x1 link
  - PCIe 2.0 x1 is 500 MB/s (4 Gb/s) max in each direction, ~400-450 MB/s in practice, shared by both drives
  - the link is the bottleneck for sequential transfers: the drives support PCIe 3.0 x4
  - forcing the Pi 5 connector to PCIe 3.0 won't help, the ASM1182e switch is PCIe 2.0 only

**Drives**:

- (malinka1)**HXY HYV256X3 (NVMe SSD, 256 GB):** boot, root
- (malinka1)**SK hynix HFS256GD9TNG-62A0A (NVMe SSD, 256 GB):** Ceph OSD (whole disk)
- (malinka2, malinka3)**"SSD 240GB" (no-name 2.5" SATA SSD, 240 GB, FW V0728A0):** boot, root, Ceph OSD (`sda3`)
- (malinka3)**Hitachi Travelstar 7K750 HTS727575A9E364 (2.5" SATA HDD, 750 GB, 7200 rpm):** media library (`/mnt/hdd`), in the Touro enclosure

```sh
# where these values come from
tr -d '\0' < /proc/device-tree/model
lscpu
lsblk -d -o NAME,SIZE,MODEL,TRAN,ROTA
lsusb; lsusb -t                  # not installed on malinka1 and malinka2, see /sys/bus/usb/devices
sudo smartctl -d sat -i /dev/sda # the drive's real model behind the USB bridge
```

## Hard Drive

```sh
# clean up partition table
wipefs -a /dev/sda
```
### USB-SATA

```sh
# check current driver
lsusb -t

# Look for Driver=uas or Driver=usb-storage in the output. uas is better, but has issues see below.
# 5000M is USB 3.0, 480M is USB 2.0

>/:  Bus 002.Port 001: Dev 001, Class=root_hub, Driver=xhci_hcd/4p, 5000M
>    |__ Port 001: Dev 002, If 0, Class=Mass Storage, Driver=uas, 5000M
```

#### usb3-sata issue:


[forums.raspberrypi.com](https://forums.raspberrypi.com/viewtopic.php?t=245931)

[Github issue](https://github.com/raspberrypi/linux/issues/3070)

Workaround:

```
# get idVendor=7825, idProduct=a2a4
lsusb
lsusb -t
dmesg -C + unplug/plug + dmesg

# At the start of the line of parameters /boot/cmdline.txt
usb-storage.quirks=7825:a2a4:u console=tt....
```


## Power

### Pi 5 usb-boot
```
# usb-boot requires 5v/5a; here is a workaround
echo "usb_max_current_enable=1" >> /boot/firmware/config.txt
```

### Pi 5 Power requirement
```
The Pi 5 expects 5v / 5a to enable usb boot. In USB Power Delivery, anything that goes above 3A requires a special 'e-marked' cable. Even though 5x5 is 25W, the PSU needs to support these more than 3A stuff. With most 27W PSU you'll find on the market, they will only provide up to 9V / 3A so they won't be good for the Pi.

Check - PDO (Power Delivery Object) and you'll be able to see if 5v / 5a is supported or not that way.
```



## Performance tests

```sh
hdparm -tT --direct /dev/sda
```

```sh
# fio tests script 
../scripts/fio_drive_test.sh
```


### Fio Results
>Sandisk ultra 32G A1 microSD (debian, custom power)
 - Linear read: 44 Mi/s
 - Random read: 2886 IOPS
 - Linear write: 23 Mi/s
 - Random write: 771 IOPS
 - Random write single thread: 236 IOPS

>ChineseSSD USB-SATA Driver=uas (debian, custom power)
 - Linear read: 340 Mi/s
 - Random read: 16993 IOPS
 - Linear write: 278 Mi/s
 - Random write: 25567 IOPS
 - Random write single thread: 804 IOPS

 Same as ^^^^ Driver=usb-storage
 - Linear read: 279Mi/s
 - Random read: 4653 IOPS
 - Linear write: 233Mi/s
 - Random write: 1793 IOPS
 - Random write single thread: 783 IOPS

>KingstonSSD(old)  USB-SATA Driver=usb-storage (alma, Pi power adapter)
 - Linear read: 211Mi/s
 - Random read: 3133 IOPS
 - Linear write: 177Mi/s
 - Random write: 779 IOPS
 - Random write single thread: 1019 IOPS

 Same as ^^^^ Driver=uas
 - Linear read: 348Mi/s
 - Random read: 18587 IOPS
 - Linear write: 212Mi/s
 - Random write: 4597 IOPS
 - Random write single thread: 1138 IOPS

>NVMe 24HY08000831  HYV256X3 (HXY) 256.06 FW APF1M3R1 (debian Pi5)
 - Linear read: 431Mi/s
 - Random read: 107677 IOPS
 - Linear write: 422Mi/s
 - Random write: 49227 IOPS
 - Random write single thread: 978 IOPS