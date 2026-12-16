# Aviso de Privacidad Integral — PrestaLab

**Responsable:** Proyecto académico **PrestaLab** (Equipo Noble, Licenciatura en Ingeniería de Software, Facultad de Ingeniería Mochis, Universidad Autónoma de Sinaloa, Los Mochis, Sinaloa, México).  
**Marco normativo:** Ley Federal de Protección de Datos Personales en Posesión de los Particulares (LFPDPPP).

## 1. Datos personales recabados
- Nombre completo del estudiante o encargado de laboratorio.
- Correo electrónico institucional y número telefónico de contacto.
- Matrícula académica (`student_id_number`) y programa educativo (`career_id`).
- Historial de solicitudes, códigos QR de entrega, fechas de préstamo/devolución, calificaciones e incidencias.
- Fotografías **exclusivamente de los equipos de laboratorio** al momento de la entrega o devolución (no se solicitan ni aceptan fotografías de rostros ni identificaciones oficiales).

## 2. Finalidades del tratamiento
- **Finalidades primarias:** autenticar el acceso mediante roles diferenciados, validar la entrega física mediante código QR, controlar el inventario y disponibilidad de equipo en tiempo real, registrar evidencias del estado físico del material y gestionar incidencias o sanciones administrativas.
- **Finalidades secundarias:** generar reportes estadísticos agregados y anonimizados sobre demanda de equipo por carrera para planeación docente.

## 3. Política estricta de no biometría (Amazon Rekognition)
El módulo inteligente de análisis de evidencias (Práctica 18) utiliza exclusivamente las operaciones no biométricas `DetectLabels` y `DetectText` para validar etiquetas de activo y tipo de equipo. **No se emplea reconocimiento facial ni se crean colecciones biométricas.** Si se detecta la presencia de una persona o rostro en una fotografía, la evidencia se rechaza automáticamente y se bloquea su almacenamiento en Amazon S3.

## 4. Medidas de seguridad y conservación
- Cifrado en tránsito obligatorio mediante HTTPS (TLS 1.2+ en Amazon CloudFront) y TLSv1.3 en PostgreSQL (`sslmode=require`).
- Cifrado en reposo en Amazon RDS (KMS), volúmenes EBS (`EbsEncryptionByDefault=true`), Amazon S3 privado (SSE-S3 AES256 con bloqueo público total) y contraseñas almacenadas con `bcrypt`.
- Expiración automática de evidencias en Amazon S3 a los 365 días mediante reglas Lifecycle.

## 5. Ejercicio de derechos ARCO
Los titulares pueden solicitar el Acceso, Rectificación, Cancelación u Oposición al tratamiento de sus datos personales enviando solicitud a la administración del proyecto (`equiponoblereach67@gmail.com`) o ante la coordinación de laboratorios de la FIM-UAS, con respuesta en un plazo máximo de 20 días hábiles.
