-- Almacena las reservas en tabla auxiliar
-- AFTER INSERT/UPDATE/DELETE
DECLARE

  code VARCHAR;
  curr_user VARCHAR;
  reg RECORD;
  cur CURSOR FOR
    SELECT *
    FROM "Resource"."Resource"
    WHERE "Code" LIKE CONCAT(code, '%')
    OR code LIKE CONCAT("Code", '%');

BEGIN

  -- Superuser ROLE
  curr_user := CURRENT_USER;
  -- Usuario real para la auditoría (Admin.audit)
  PERFORM set_config('core.user', COALESCE(NULLIF(current_setting('core.user', true), ''), CURRENT_USER), true);
  RESET ROLE;
 
  -- Borra todos los registros relacionados con ese bloqueo
  IF TG_OP = 'DELETE' THEN
    DELETE FROM "Booking"."Booking_detail" WHERE "Booking_id" = OLD.id;
    EXECUTE 'SET ROLE "' || curr_user || '"';
    RETURN OLD;
  END IF;
  DELETE FROM "Booking"."Booking_detail" WHERE "Booking_id" = NEW.id;
  IF NEW."Resource_id" IS NULL THEN
    EXECUTE 'SET ROLE "' || curr_user || '"';
    RETURN NEW;
  END IF;
 
  -- Ignora los estados que no bloquean o las dependientes de una B2B master
  -- WARNING: Las canceladas no bloquean, pero desaparecen del planning...
  IF NEW."Master_id" IS NOT NULL OR NEW."Status" IN ('solicitud', 'solicitudpagada', 'alternativas', 'alternativaspagada', 'descartada', 'descartadapagada', 'cancelada', 'caducada') THEN
    EXECUTE 'SET ROLE "' || curr_user || '"';
    RETURN NEW;
  END IF;

  -- Obtiene el código del recurso
  SELECT "Code" INTO code FROM "Resource"."Resource" WHERE id = NEW."Resource_id";

  -- Recorre todos los padres e hijos del recurso
  OPEN cur;
  FETCH cur INTO reg;
  WHILE (FOUND) LOOP
 
    -- Inserta los bloqueos de la reserva
    INSERT INTO "Booking"."Booking_detail" (
      "Availability_id", "Booking_id", "Booking_group_id", "Booking_rooming_id", "Resource_id", "Building_id",
      "Status", "Date_from", "Date_to", "Lock", "Billing_type", "Billing_type_last"
    )
    VALUES (
      NULL, NEW.id, NULL, NULL, reg.id, reg."Building_id",
      NEW."Status", NEW."Date_from", NEW."Date_to", (CASE WHEN reg.id = NEW."Resource_id" THEN FALSE ELSE TRUE END),
      NEW."Billing_type", NEW."Billing_type_last"
    );

    -- Siguiente registro
     FETCH cur INTO reg;
  END LOOP;
  CLOSE cur;
 
  -- Return
  EXECUTE 'SET ROLE "' || curr_user || '"';
  RETURN NEW;

END;