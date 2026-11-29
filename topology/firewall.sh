#!/bin/bash
set -e

SERVER_IP="10.0.3.2"
ALLOWED_PORTS="80 443 8000 8080 1883 8883"
RATE_LIMIT="15/sec"
RATE_BURST="30"

sysctl -w net.ipv4.ip_forward=1 >/dev/null

iptables -F
iptables -X
iptables -Z

iptables -P INPUT DROP
iptables -P FORWARD DROP
iptables -P OUTPUT ACCEPT

iptables -A INPUT -i lo -j ACCEPT
iptables -A INPUT -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
iptables -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

iptables -N RATE_LIMIT
iptables -A RATE_LIMIT -m limit --limit "$RATE_LIMIT" --limit-burst "$RATE_BURST" -j ACCEPT
iptables -A RATE_LIMIT -j DROP

# Chỉ cho phép kết nối TCP mới tới đúng các cổng mở đi qua RATE_LIMIT
for port in $ALLOWED_PORTS; do
    iptables -A FORWARD -p tcp -d "$SERVER_IP" --dport "$port" -m conntrack --ctstate NEW -j RATE_LIMIT
done

iptables -A FORWARD -p icmp --icmp-type echo-request -m limit --limit 5/sec --limit-burst 10 -j ACCEPT
iptables -A FORWARD -p icmp --icmp-type echo-reply -j ACCEPT
iptables -A INPUT -p icmp --icmp-type echo-request -m limit --limit 5/sec --limit-burst 10 -j ACCEPT
iptables -A INPUT -p icmp --icmp-type echo-reply -j ACCEPT

echo "Da cap nhat firewall.sh."
