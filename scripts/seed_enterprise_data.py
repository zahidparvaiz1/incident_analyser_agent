import random
from datetime import datetime, timedelta

import psycopg2

from config import DB_HOST, DB_NAME, DB_PASSWORD, DB_PORT, DB_USER


random.seed(42)


SERVICE_CATALOG = [
    ("Identity Access Platform", "IAM Operations", "authentication", "Tier-0"),
    ("Payments Gateway API", "Payments Engineering", "api", "Tier-1"),
    ("Order Management Platform", "Commerce Platform", "application", "Tier-1"),
    ("Customer Notification Service", "Messaging Operations", "messaging", "Tier-1"),
    ("Realtime Fraud Scoring", "Risk Engineering", "kafka", "Tier-1"),
    ("Product Search Cluster", "Search Engineering", "elasticsearch", "Tier-1"),
    ("Session State Service", "Platform SRE", "redis", "Tier-1"),
    ("Finance Reporting Warehouse", "Data Platform", "oracle", "Tier-2"),
    ("Billing Reconciliation", "Finance Systems", "sqlserver", "Tier-2"),
    ("Internal Developer Portal", "Developer Experience", "linux", "Tier-3"),
    ("Virtual Desktop Service", "Workplace Engineering", "windows", "Tier-2"),
    ("Kubernetes Shared Platform", "Cloud Platform", "kubernetes", "Tier-0"),
    ("VMware Virtualization Fabric", "Core Infrastructure", "vmware", "Tier-0"),
    ("Global DNS Resolver", "Network Operations", "dns", "Tier-0"),
    ("Edge Load Balancing", "Network Operations", "loadbalancer", "Tier-0"),
    ("Enterprise Service Bus", "Integration Engineering", "rabbitmq", "Tier-1"),
    ("PostgreSQL Customer Ledger", "Database Operations", "postgresql", "Tier-1"),
    ("Azure Integration Hub", "Cloud Engineering", "azure", "Tier-2"),
    ("AWS Data Lake Ingestion", "Cloud Engineering", "aws", "Tier-2"),
    ("Observability Control Plane", "Monitoring Engineering", "monitoring", "Tier-1"),
    ("Storage Replication Fabric", "Storage Engineering", "storage", "Tier-0"),
    ("CI/CD Release Orchestrator", "Release Engineering", "cicd", "Tier-1"),
]

REGIONS = ["us-east-1", "us-west-2", "eu-west-1", "ap-southeast-1", "ca-central-1"]
ENVIRONMENTS = ["Production", "Staging", "Disaster-Recovery"]
SEVERITY_LEVELS = ["Critical", "High", "Medium", "Low"]
SEVERITY_WEIGHTS = [0.20, 0.35, 0.30, 0.15]
STATUS_LEVELS = ["Resolved", "In Progress", "Monitoring", "Open"]
STATUS_WEIGHTS = [0.55, 0.20, 0.15, 0.10]

ROOT_CAUSE_BANK = {
    "networking": [
        "asymmetric routing introduced packet loss on inter-AZ transit",
        "BGP flap on core router caused intermittent reachability",
        "firewall policy drift blocked east-west service calls",
    ],
    "databases": [
        "connection pool exhaustion after traffic burst",
        "lock contention on high-write transactional table",
        "replica lag exceeded failover threshold",
    ],
    "kubernetes": [
        "cluster autoscaler saturation delayed pod scheduling",
        "misconfigured liveness probe triggered restart storms",
        "node pressure evicted latency-sensitive workloads",
    ],
    "vmware": [
        "datastore latency spike caused VM stun events",
        "ESXi host memory ballooning degraded guest performance",
        "vMotion contention impacted critical workloads",
    ],
    "linux": [
        "inode exhaustion on log partition",
        "kernel OOM killer terminated application worker processes",
        "systemd dependency chain delayed service startup",
    ],
    "windows": [
        "GPO deployment regression delayed authentication services",
        "LSASS CPU saturation impacted domain login throughput",
        "patch baseline mismatch introduced service dependency failure",
    ],
    "azure": [
        "managed identity token throttling caused API failures",
        "regional service quota limit hit under burst load",
        "private endpoint DNS resolution mismatch",
    ],
    "aws": [
        "NLB target deregistration race during rolling deployment",
        "EKS control plane API throttling",
        "RDS parameter drift increased lock wait timeouts",
    ],
    "ad": [
        "domain controller replication backlog",
        "Kerberos clock skew exceeded tolerance",
        "stale SPN mapping broke constrained delegation",
    ],
    "dns": [
        "stale resolver cache after DNS record rotation",
        "authoritative zone transfer delay",
        "split-horizon DNS misconfiguration",
    ],
    "storage": [
        "storage array cache pressure increased write latency",
        "path failover did not trigger on one SAN fabric",
        "snapshot retention exhausted available pool capacity",
    ],
    "monitoring": [
        "metrics ingestion backlog delayed alert evaluation",
        "alert routing policy override suppressed escalation",
        "high-cardinality labels caused query timeout",
    ],
    "cicd": [
        "incomplete rollback artifact promoted to production",
        "pipeline concurrency lock held by stale runner",
        "canary analysis gate misconfigured",
    ],
    "api": [
        "upstream timeout budget too low for dependency latency",
        "JWT validation key rotation lag across nodes",
        "rate limit policy misapplied to internal service account",
    ],
    "authentication": [
        "token signing service latency exceeded login SLA",
        "session cache eviction spike after node failover",
        "MFA provider callback timeout",
    ],
    "messaging": [
        "queue depth surge exceeded consumer throughput",
        "dead-letter routing key mismatch",
        "ack timeout too aggressive for downstream processing",
    ],
    "kafka": [
        "consumer group rebalance storm",
        "ISR shrink event under broker disk pressure",
        "producer retries amplified partition hotspot",
    ],
    "rabbitmq": [
        "mirrored queue sync lag",
        "connection churn exhausted file descriptors",
        "exchange binding misconfiguration",
    ],
    "postgresql": [
        "autovacuum lag increased bloat and query latency",
        "checkpoint spikes caused write stall",
        "transaction ID wraparound protection triggered emergency vacuum",
    ],
    "oracle": [
        "undo tablespace pressure during batch window",
        "AWR-identified plan regression after stats refresh",
        "ASM rebalance contention",
    ],
    "sqlserver": [
        "tempdb contention on allocation pages",
        "parameter sniffing regression after deployment",
        "AlwaysOn replica synchronization lag",
    ],
    "redis": [
        "eviction policy triggered under memory saturation",
        "replica sync backlog after failover",
        "hot key pattern amplified single-shard latency",
    ],
    "elasticsearch": [
        "shard imbalance increased search fan-out latency",
        "heap pressure triggered frequent GC pauses",
        "index refresh interval too aggressive under ingest burst",
    ],
    "loadbalancer": [
        "health-check path mismatch deregistered healthy targets",
        "SSL policy mismatch rejected client handshakes",
        "session persistence misconfiguration skewed traffic",
    ],
}

RESOLUTION_ACTIONS = [
    "Applied targeted configuration rollback and validated service recovery across all regions.",
    "Scaled critical components and tuned concurrency thresholds to restore SLA.",
    "Rebalanced traffic, drained unhealthy nodes, and verified dependency health checks.",
    "Patched runtime configuration, restarted affected workloads in controlled sequence, and monitored stabilization.",
    "Executed runbook-guided mitigation, coordinated with owning teams, and confirmed business transaction recovery.",
]

CATEGORIES = [
    "Networking", "Database", "Kubernetes", "VMware", "Linux", "Windows", "Azure", "AWS", "Active Directory",
    "DNS", "Storage", "Monitoring", "CI/CD", "API", "Authentication", "Messaging", "Kafka", "RabbitMQ",
    "PostgreSQL", "Oracle", "SQL Server", "Redis", "Elasticsearch", "Load Balancer"
]

CAT_TO_DOMAIN = {
    "Networking": "networking",
    "Database": "databases",
    "Kubernetes": "kubernetes",
    "VMware": "vmware",
    "Linux": "linux",
    "Windows": "windows",
    "Azure": "azure",
    "AWS": "aws",
    "Active Directory": "ad",
    "DNS": "dns",
    "Storage": "storage",
    "Monitoring": "monitoring",
    "CI/CD": "cicd",
    "API": "api",
    "Authentication": "authentication",
    "Messaging": "messaging",
    "Kafka": "kafka",
    "RabbitMQ": "rabbitmq",
    "PostgreSQL": "postgresql",
    "Oracle": "oracle",
    "SQL Server": "sqlserver",
    "Redis": "redis",
    "Elasticsearch": "elasticsearch",
    "Load Balancer": "loadbalancer",
}


def build_cmdb_rows() -> list[tuple[str, str, str, str]]:
    rows = []
    ci_index = 1
    for svc_name, owner_team, domain, criticality in SERVICE_CATALOG:
        for env in ENVIRONMENTS:
            for region in REGIONS:
                if env != "Production" and random.random() < 0.35:
                    continue

                app_ci = f"{domain[:4]}-{region.replace('-', '')}-{env[:3].lower()}-app-{ci_index:02d}"
                db_ci = f"{domain[:4]}-{region.replace('-', '')}-{env[:3].lower()}-db-{ci_index:02d}"
                lb_ci = f"{domain[:4]}-{region.replace('-', '')}-{env[:3].lower()}-lb-{ci_index:02d}"
                node_ci = f"{domain[:4]}-{region.replace('-', '')}-{env[:3].lower()}-node-{ci_index:02d}"

                health = random.choices(["Healthy", "Degraded", "Impaired"], weights=[0.75, 0.20, 0.05])[0]
                dep_text = f"DependsOn:{db_ci},{lb_ci};Criticality:{criticality};Health:{health}"
                svc_meta = f"{svc_name} | Region:{region} | {dep_text}"

                rows.append((app_ci, svc_meta, owner_team, env))
                rows.append((db_ci, svc_meta, "Database Operations" if domain in ["oracle", "postgresql", "sqlserver"] else owner_team, env))
                rows.append((lb_ci, svc_meta, "Network Operations", env))
                rows.append((node_ci, svc_meta, "Cloud Platform" if domain in ["kubernetes", "aws", "azure"] else owner_team, env))

                ci_index += 1

    random.shuffle(rows)
    return rows[:420]


def build_kb_rows() -> list[tuple[str, str, str]]:
    rows = []
    for i in range(1, 191):
        svc_name, _, domain, _ = random.choice(SERVICE_CATALOG)
        region = random.choice(REGIONS)
        env = random.choice(ENVIRONMENTS)
        rc_key = domain if domain in ROOT_CAUSE_BANK else random.choice(list(ROOT_CAUSE_BANK.keys()))
        root = random.choice(ROOT_CAUSE_BANK[rc_key])

        title = f"KB-{i:04d}: {svc_name} - {domain.upper()} degradation triage and recovery"
        keywords = f"{domain}, {svc_name.lower()}, incident response, root cause, latency, timeout, region {region}"
        symptoms = f"Symptoms: Elevated error rate, latency spikes, and intermittent service failures in {env} ({region}) for {svc_name}."
        troubleshooting = (
            "Troubleshooting Steps: 1) Validate service health checks and dependency status. "
            "2) Inspect recent deployment and configuration changes. "
            "3) Review resource saturation metrics and log correlation across application, network, and database tiers. "
            "4) Compare with similar historical incidents and known patterns."
        )
        permanent_resolution = (
            f"Permanent Resolution: Addressed primary fault by resolving '{root}', hardened runtime settings, and validated rollback/failover controls."
        )
        prevention = (
            "Prevention: Add pre-incident capacity thresholds, improve alert routing, update runbooks with decision trees, and enforce post-change verification checkpoints."
        )
        content = (
            f"Keywords: {keywords}\n"
            f"{symptoms}\n"
            f"Root Cause: {root}.\n"
            f"{troubleshooting}\n"
            f"{permanent_resolution}\n"
            f"{prevention}"
        )
        rows.append((f"KB{i:04d}", title, content))
    return rows


def build_incident_rows(cmdb_rows: list[tuple[str, str, str, str]], kb_rows: list[tuple[str, str, str]]) -> list[tuple[str, str, str, str, str, str]]:
    rows = []
    start = datetime.now() - timedelta(days=180)

    for i in range(1, 351):
        svc_name, owner_team, _, _ = random.choice(SERVICE_CATALOG)
        category = random.choice(CATEGORIES)
        dkey = CAT_TO_DOMAIN[category]
        root = random.choice(ROOT_CAUSE_BANK[dkey])
        severity = random.choices(SEVERITY_LEVELS, weights=SEVERITY_WEIGHTS)[0]
        status = random.choices(STATUS_LEVELS, weights=STATUS_WEIGHTS)[0]
        env = random.choices(ENVIRONMENTS, weights=[0.75, 0.20, 0.05])[0]
        region = random.choice(REGIONS)

        opened = start + timedelta(hours=random.randint(1, 24 * 180))
        resolved = opened + timedelta(minutes=random.randint(25, 720))

        svc_cis = [r[0] for r in cmdb_rows if svc_name in r[1] and r[3] == env]
        if not svc_cis:
            svc_cis = [r[0] for r in cmdb_rows if svc_name in r[1]]
        impacted = random.sample(svc_cis, k=min(len(svc_cis), random.choice([1, 2]) if svc_cis else 0)) if svc_cis else []

        kb_refs = random.sample(kb_rows, k=random.choice([1, 1, 2]))
        kb_text = ", ".join([k[0] for k in kb_refs])

        business_impact = random.choice([
            "customer login failures exceeded SLA",
            "checkout completion rate dropped below threshold",
            "batch settlement jobs missed processing window",
            "API error budget consumed for the hour",
            "regional transaction throughput degraded",
            "internal engineering productivity impacted",
        ])

        title = f"{severity}: {svc_name} {category} incident in {env} ({region})"
        description = (
            f"Opened: {opened.strftime('%Y-%m-%d %H:%M:%S')} UTC | Severity: {severity} | Service: {svc_name} | "
            f"Environment: {env} | Region: {region} | Owner Team: {owner_team}. "
            f"Symptoms observed include elevated latency, intermittent errors, and degraded availability. "
            f"Affected CIs: {', '.join(impacted) if impacted else 'none explicitly mapped'}. "
            f"Business Impact: {business_impact}. "
            f"Primary fault pattern indicates {root}. "
            f"Related Knowledge Articles: {kb_text}."
        )
        resolution = (
            f"Resolved At: {resolved.strftime('%Y-%m-%d %H:%M:%S')} UTC. "
            f"Root Cause: {root}. "
            f"Resolution: {random.choice(RESOLUTION_ACTIONS)} "
            f"Applied runbook references: {kb_text}. "
            f"Post-incident action: owner team {owner_team} completed validation in {region}."
        )

        rows.append((f"INC{200000 + i:06d}", title, description, category, status, resolution))

    return rows


def main() -> None:
    cmdb_rows = build_cmdb_rows()
    kb_rows = build_kb_rows()
    incident_rows = build_incident_rows(cmdb_rows, kb_rows)

    conn = psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        database=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
    )
    cur = conn.cursor()

    cur.execute("DELETE FROM incidents")
    cur.execute("DELETE FROM knowledge_articles")
    cur.execute("DELETE FROM cmdb_items")

    cur.executemany(
        "INSERT INTO cmdb_items (ci_name, service_name, owner, environment) VALUES (%s, %s, %s, %s)",
        cmdb_rows,
    )
    cur.executemany(
        "INSERT INTO knowledge_articles (article_id, title, content) VALUES (%s, %s, %s)",
        kb_rows,
    )
    cur.executemany(
        "INSERT INTO incidents (incident_id, title, description, category, status, resolution) VALUES (%s, %s, %s, %s, %s, %s)",
        incident_rows,
    )
    conn.commit()

    cur.execute("SELECT COUNT(*) FROM incidents")
    incidents_count = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM knowledge_articles")
    kb_count = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM cmdb_items")
    cmdb_count = cur.fetchone()[0]

    cur.close()
    conn.close()

    print(f"Inserted incidents: {incidents_count}")
    print(f"Inserted knowledge_articles: {kb_count}")
    print(f"Inserted cmdb_items: {cmdb_count}")


if __name__ == "__main__":
    main()
