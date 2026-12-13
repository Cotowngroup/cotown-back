-- UPDATE que no cambia nada
-- Trigger BEFORE UPDATE que debe ejecutarse el último de los BEFORE de la tabla: <Tabla>_B9_unchanged.
-- Compara la fila final (ya calculada por los demás triggers) con la anterior, sin los campos de auditoría.
--   - En cascada (lanzado desde otro trigger): no se escribe la fila ni se disparan sus triggers AFTER.
--   - Directo (ERP, API, scripts con SET id = id): se escribe, pero conserva Updated_by/Updated_at.
BEGIN

  IF (to_jsonb(NEW) - 'Updated_at' - 'Updated_by') = (to_jsonb(OLD) - 'Updated_at' - 'Updated_by') THEN

    -- Cascada sin cambios: se descarta
    IF pg_trigger_depth() > 1 THEN
      RETURN NULL;
    END IF;

    -- Directo sin cambios: se mantiene la auditoría anterior
    NEW."Updated_by" := OLD."Updated_by";
    NEW."Updated_at" := OLD."Updated_at";

  END IF;

  RETURN NEW;

END;
