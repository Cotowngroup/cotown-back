-- Borra el usuario y rol de BD
-- AFTER DELETE
DECLARE

  user_name VARCHAR;
 
BEGIN

  -- Usuario real para la auditoría (Admin.audit)
  PERFORM set_config('core.user', COALESCE(NULLIF(current_setting('core.user', true), ''), CURRENT_USER), true);
  RESET ROLE;
  user_name := CONCAT('P', LPAD(OLD.id::text, 6, '0'));
  DELETE FROM "Models"."User" WHERE "username" = user_name;
  IF EXISTS (SELECT * FROM pg_roles WHERE rolname = user_name) THEN
    EXECUTE 'DROP ROLE "' || user_name || '"';
  END IF;
  RETURN OLD;

END;
