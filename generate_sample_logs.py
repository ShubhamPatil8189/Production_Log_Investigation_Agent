"""
Generate a realistic sample log file for testing the system.
Run: python generate_sample_logs.py
Creates: sample_logs/production_sample.log
"""
import random
import os
from datetime import datetime, timedelta

SERVICES = ['api-gateway', 'auth-service', 'payment-service', 'user-service', 'order-service', 'inventory-service', 'notification-service']
HOSTS = ['prod-web-01', 'prod-web-02', 'prod-api-01', 'prod-api-02', 'prod-worker-01']

INFO_MSGS = [
    "Request processed successfully",
    "User authenticated",
    "Cache hit for key: user_profile_{id}",
    "Database query completed in {ms}ms",
    "Health check passed",
    "Message published to queue",
    "Session created for user {id}",
    "Response sent: 200 OK",
    "Config reloaded",
]

WARN_MSGS = [
    "High memory usage: {pct}% of available RAM",
    "Slow query detected: {ms}ms for collection users",
    "Connection pool at {pct}% capacity",
    "Retry {n}/3 for external API call",
    "Cache miss rate elevated: {pct}%",
    "Rate limit approaching for tenant {id}",
]

ERROR_MSGS = [
    "Connection refused: mongodb://db:27017 - retrying...",
    "Payment gateway timeout after 30s",
    "Failed to process order #{id}: insufficient inventory",
    "Database connection pool exhausted",
    "JWT token validation failed: signature mismatch",
    "Redis connection lost - falling back to DB",
    "NullPointerException at UserService.java:142",
    "HTTP 503 Service Unavailable from inventory-service",
    "Transaction rolled back: deadlock detected",
]

CRITICAL_MSGS = [
    "FATAL: Out of memory - OOM killer invoked",
    "CRITICAL: Database master is unreachable",
    "FATAL: Disk full - unable to write transaction log",
    "PANIC: Unhandled exception in payment processor",
    "CRITICAL: SSL certificate expired for api.example.com",
    "FATAL: Message queue is full - 100000/100000 messages",
]

STACK_TRACE = """java.lang.NullPointerException: Cannot invoke method getValue() on null object
\tat com.example.service.OrderService.processOrder(OrderService.java:87)
\tat com.example.api.OrderController.createOrder(OrderController.java:42)
\tat sun.reflect.NativeMethodAccessorImpl.invoke0(Native Method)"""


def rand_msg(msgs):
    m = random.choice(msgs)
    return m.format(
        id=random.randint(1000, 9999),
        ms=random.randint(100, 10000),
        pct=random.randint(70, 99),
        n=random.randint(1, 3),
    )


def generate_logs(n=2000, anomaly_burst=True):
    lines = []
    ts = datetime.now() - timedelta(hours=4)

    # Normal phase
    for _ in range(int(n * 0.7)):
        ts += timedelta(seconds=random.uniform(0.1, 2))
        level = random.choices(
            ['DEBUG', 'INFO', 'WARNING'],
            weights=[10, 75, 15]
        )[0]
        service = random.choice(SERVICES)
        host = random.choice(HOSTS)
        msg = rand_msg(INFO_MSGS if level == 'INFO' else (WARN_MSGS if level == 'WARNING' else INFO_MSGS))
        trace = f"trace_id={random.randint(100000, 999999)}"
        line = f"{ts.isoformat()} [{level}] {service} host={host} {trace} - {msg}"
        lines.append(line)

    # Anomaly burst (simulate incident)
    if anomaly_burst:
        burst_start = ts
        for _ in range(int(n * 0.25)):
            ts += timedelta(seconds=random.uniform(0.05, 0.5))
            level = random.choices(
                ['ERROR', 'CRITICAL', 'WARNING'],
                weights=[60, 20, 20]
            )[0]
            service = random.choice(['payment-service', 'order-service', 'inventory-service'])
            host = 'prod-api-01'
            msg = rand_msg(CRITICAL_MSGS if level == 'CRITICAL' else ERROR_MSGS)
            line = f"{ts.isoformat()} [{level}] {service} host={host} - {msg}"
            lines.append(line)
            # Occasionally add stack trace
            if level in ('ERROR', 'CRITICAL') and random.random() < 0.15:
                for stl in STACK_TRACE.strip().splitlines():
                    ts += timedelta(milliseconds=1)
                    lines.append(f"{ts.isoformat()} [{level}] {service} host={host} - {stl.strip()}")

    # Recovery phase
    for _ in range(int(n * 0.05)):
        ts += timedelta(seconds=random.uniform(1, 5))
        service = random.choice(SERVICES)
        lines.append(f"{ts.isoformat()} [INFO] {service} - Service recovered. All systems operational.")

    random.shuffle(lines[:int(n * 0.7)])  # shuffle only normal phase
    return lines


if __name__ == '__main__':
    os.makedirs('sample_logs', exist_ok=True)
    logs = generate_logs(2000)
    path = 'sample_logs/production_sample.log'
    with open(path, 'w') as f:
        f.write('\n'.join(logs))
    print(f"Generated {len(logs)} log lines -> {path}")
    print(f"Approximate anomalies: ~{int(len(logs) * 0.25)} (ERROR/CRITICAL burst)")
