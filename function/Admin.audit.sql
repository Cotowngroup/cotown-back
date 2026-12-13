-- Audit
DECLARE

  curr_user VARCHAR;
  record TEXT;
  changes TEXT;

BEGIN

  -- User: el real de la transacción si un trigger lo guardó antes de su RESET ROLE; si no, el actual
  curr_user := COALESCE(NULLIF(current_setting('core.user', true), ''), CURRENT_USER);
  
  -- Insert data
  IF TG_OP = 'INSERT' THEN
    NEW."Created_by" := curr_user;
    NEW."Created_at" := NOW();
    --!record:= to_jsonb(NEW)::TEXT;
  END IF;

  -- Update data
  IF TG_OP = 'UPDATE' THEN
    -- El trigger (<Tabla>_B9_audit_insert) se ejecuta tras los de negocio (B1..B7), así que NEW ya es la fila final.
    IF (to_jsonb(NEW) - 'Updated_at' - 'Updated_by') = (to_jsonb(OLD) - 'Updated_at' - 'Updated_by') THEN
      -- Sin cambios y en cascada (lanzado desde otro trigger): no se escribe la fila ni se disparan sus AFTER
      IF pg_trigger_depth() > 1 THEN
        RETURN NULL;
      END IF;
      -- Sin cambios y directo (ERP, API, scripts con SET id = id): se escribe, con la auditoría anterior
      NEW."Updated_by" := OLD."Updated_by";
      NEW."Updated_at" := OLD."Updated_at";
    -- Usuario técnico o procesos masivos (core.skip_audit en la transacción): se conserva la auditoría anterior
    ELSIF curr_user = 'modelsadmin'
       OR COALESCE(current_setting('core.skip_audit', true), 'false') = 'true' THEN
      NEW."Updated_by" := OLD."Updated_by";
      NEW."Updated_at" := OLD."Updated_at";
    ELSE
      NEW."Updated_by" := curr_user;
      NEW."Updated_at" := NOW();
    END IF;
    --!record = to_jsonb(OLD);
    --!WITH jsonb_diff AS (
    --!  SELECT key, value AS value1, NULL::jsonb AS value2
    --!  FROM jsonb_each(to_jsonb(OLD))
    --!  WHERE NOT (key, value) IN (SELECT key, value FROM jsonb_each(to_jsonb(NEW))) AND jsonb_typeof(value) <> 'object'
    --!  UNION ALL
    --!  SELECT key, NULL::jsonb, value AS value2
    --!  FROM jsonb_each(to_jsonb(NEW))
    --!  WHERE NOT (key, value) IN (SELECT key, value FROM jsonb_each(to_jsonb(OLD))) AND jsonb_typeof(value) <> 'object'
    --!)
    --!SELECT jsonb_object_agg(key, COALESCE(value1, value2))
    --!INTO changes
    --!FROM jsonb_diff;
  END IF;

  -- Delete data
  --!IF TG_OP = 'DELETE' THEN
  --!  record = to_jsonb(OLD);
  --!END IF;
  --!IF curr_user <> 'modelsadmin' AND curr_user <> 'postgres' THEN
  --!  INSERT INTO "Admin"."Log" ("Table", "Action", "User", "When", "Record", "Changes")
  --!  VALUES (TG_TABLE_NAME, TG_OP, curr_user, NOW(), record, changes);
  --!END IF;

  -- Return
  IF TG_OP = 'DELETE' THEN
    RETURN OLD;
  END IF;
  RETURN NEW;

END;