# Official K8 audit (Hiệp)
Source attachment: official_k8.zip, 3310482 bytes.
SHA-256: 5874b985a6192da533b9e149b76da2235360c2598a889d8c0e0103ec169430d6
Expected Git blob SHA-1: a170b9bcacea8a8de9b92ce47a49f4b47b4ada37
The original ZIP remains in the conversation attachment; it is NOT yet uploaded to GitHub. Upload the unmodified archive in this directory.
Re-audited ZIP CRC, all 18 runs, 1200 unique sent keys per run, receive timestamps and cutoff, PCAP frame records, capture drop logs, and four qdisc phases; 21600 sent, 20970 received by cutoff, six modes with three repetitions each; no duplicate received or late rows, no failed runs. Blackout duration 10.000253272–10.060365184 s. RTT 20 ms target, 10 Mbps configured; recovery refers to application data, not forced TCP reconnect. See official_audit_runs.csv and official_summary.csv; no new Mininet measurements. K10 offline pilot remains limited to four independent network conditions; first reprocess existing raw K1/K2/K4 if possible before requesting additional runs.
