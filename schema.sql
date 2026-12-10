CREATE TABLE IF NOT EXISTS solicitudes (
    id INTEGER PRIMARY KEY,
    titulo TEXT NOT NULL,
    descripcion TEXT NOT NULL,
    prioridad TEXT NOT NULL CHECK (prioridad IN ('baja', 'media', 'alta')),
    estado TEXT NOT NULL CHECK (estado IN ('abierta', 'en_progreso', 'cerrada')),
    ultimo_motivo_reapertura TEXT
);
