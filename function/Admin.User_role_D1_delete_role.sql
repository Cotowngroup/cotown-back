-- Desasignacion de rol
-- AFTER DELETE
DECLARE

  rol_name VARCHAR;
  user_name VARCHAR;
  curr_user VARCHAR;

BEGIN

  -- Superuser ROLE
  curr_user := CURRENT_USER;
  -- Usuario real para la auditoría (Admin.audit)
  PERFORM set_config('core.user', COALESCE(NULLIF(current_setting('core.user', true), ''), CURRENT_USER), true);
  RESET ROLE; 

  -- Get user name
  SELECT "User_name" INTO user_name FROM "Admin"."User" WHERE id = OLD."User_id";

  -- Borra el rol de Airflows
  DELETE FROM "Models"."UserRole" WHERE "role" = OLD."Role_id" AND "user" = (SELECT id FROM "Models"."User" WHERE "username" = user_name);

  -- Borra el rol
  IF EXISTS (SELECT * FROM pg_roles WHERE rolname = user_name) THEN
    SELECT "name" INTO rol_name FROM "Models"."Role" WHERE id = OLD."Role_id";
    EXECUTE 'REVOKE "' || rol_name || '" FROM "' || user_name || '"';
  END IF;

  -- Return
  EXECUTE 'SET ROLE "' || curr_user || '"';
  RETURN NEW;

END;