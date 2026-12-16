# Monitoreo y Control de Costos FinOps — PrestaLab (us-east-2)

## 1. Alarmas activas en Amazon CloudWatch
- **`PrestaLab-EC2-CPU-Alta`**: `AWS/EC2` `CPUUtilization > 80%` durante 2 periodos de 5 minutos (`i-09f11e984f54b4847`).
- **`PrestaLab-RDS-CPU-Alta`**: `AWS/RDS` `CPUUtilization > 80%` durante 2 periodos de 5 minutos (`prestalab-db`).

```bash
aws cloudwatch put-metric-alarm --region us-east-2   --alarm-name "PrestaLab-EC2-CPU-Alta"   --namespace "AWS/EC2" --metric-name "CPUUtilization"   --dimensions "Name=InstanceId,Value=i-09f11e984f54b4847"   --statistic Average --period 300 --evaluation-periods 2   --threshold 80 --comparison-operator GreaterThanThreshold   --treat-missing-data notBreaching

aws cloudwatch put-metric-alarm --region us-east-2   --alarm-name "PrestaLab-RDS-CPU-Alta"   --namespace "AWS/RDS" --metric-name "CPUUtilization"   --dimensions "Name=DBInstanceIdentifier,Value=prestalab-db"   --statistic Average --period 300 --evaluation-periods 2   --threshold 80 --comparison-operator GreaterThanThreshold   --treat-missing-data notBreaching
```

## 2. Tablero operativo y FinOps
- **CloudWatch Dashboard:** `PrestaLab-Operacion-P17` (CPU EC2, red entrante/saliente y latencia Rekognition).
- **AWS Budgets:** `PrestaLab-Mensual-15USD` ($15.00 USD/mes, alerta al 80%).
- **EventBridge Scheduler (horario escolar América/Mazatlán):**
  - `prestalab-encender-clases`: `cron(50 7 ? * MON-FRI *)`
  - `prestalab-apagar-clases`: `cron(10 12 ? * MON-FRI *)`
