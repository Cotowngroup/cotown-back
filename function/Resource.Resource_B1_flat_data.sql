-- Calcula y valida los campos del recurso
-- BEFORE INSERT/UPDATE
DECLARE

  code VARCHAR;
  curr_user VARCHAR;
  
BEGIN

  -- Superuser ROLE
  curr_user := CURRENT_USER;
  -- Usuario real para la auditoría (Admin.audit)
  PERFORM set_config('core.user', COALESCE(NULLIF(current_setting('core.user', true), ''), CURRENT_USER), true);
  RESET ROLE;

  -- ICal URL
  NEW."Ical" := 'https://back.cotown.com/api/v1/ical/' || replace(replace(encode(textsend(md5(NEW."Code")), 'base64'), '/', ''), '+', '');

  -- Piso?
  IF NEW."Resource_type" = 'piso' THEN
    IF NOT NEW."Code" ~ '^[A-Z]{3}\w{3}\.\w{2}\.\w{2}$' THEN
      RAISE EXCEPTION '!!!Wrong flat code %, must have XXXnnn.nn.nn format!!!Código de piso % incorrecto, debe formato XXXnnn.nn.nn!!!', NEW."Code", NEW."Code";
    END IF;
    UPDATE "Resource"."Resource"
    SET
      "Building_id" = NEW."Building_id",
      "Owner_id" = NEW."Owner_id",
      "Service_id" = NEW."Service_id",
      "Billing_type" = COALESCE("Billing_type", NEW."Billing_type"),
      "Sale_type" = COALESCE("Sale_type", NEW."Sale_type"),
      "SAP_code" = NEW."SAP_code",
      "Management_fee" = NEW."Management_fee",
      "Management_fee_no_cleaning" = NEW."Management_fee_no_cleaning",
      "Management_fee_weekly" = NEW."Management_fee_weekly",
      "Management_fee_biweekly" = NEW."Management_fee_biweekly",
      "Management_fee_monthly" = NEW."Management_fee_monthly",
      "Management_fee_marketplace" = NEW."Management_fee_marketplace",
      "Management_fee_other" = NEW."Management_fee_other"
    WHERE "Flat_id" = NEW.id
      AND id <> NEW.id
      AND (
        "Building_id" IS DISTINCT FROM NEW."Building_id" OR
        "Owner_id" IS DISTINCT FROM NEW."Owner_id" OR
        "Service_id" IS DISTINCT FROM NEW."Service_id" OR
        "Billing_type" IS NULL OR
        "Sale_type" IS NULL OR
        "SAP_code" IS DISTINCT FROM NEW."SAP_code" OR
        "Management_fee" IS DISTINCT FROM NEW."Management_fee" OR
        "Management_fee_no_cleaning" IS DISTINCT FROM NEW."Management_fee_no_cleaning" OR
        "Management_fee_weekly" IS DISTINCT FROM NEW."Management_fee_weekly" OR
        "Management_fee_biweekly" IS DISTINCT FROM NEW."Management_fee_biweekly" OR
        "Management_fee_monthly" IS DISTINCT FROM NEW."Management_fee_monthly" OR
        "Management_fee_marketplace" IS DISTINCT FROM NEW."Management_fee_marketplace" OR
        "Management_fee_other" IS DISTINCT FROM NEW."Management_fee_other"
      );
    EXECUTE 'SET ROLE "' || curr_user || '"';
    RETURN NEW;
  END IF;

  -- Habitacion
  IF NEW."Resource_type" = 'habitacion' THEN
    IF NOT NEW."Code" ~ '^[A-Z]{3}\w{3}\.\w{2}\.\w{2}\.H\d{2}$' THEN
      EXECUTE 'SET ROLE "' || curr_user || '"';
      RAISE EXCEPTION '!!!Wrong room code %, must have XXXnnn.nn.nn.Hnn format!!!Código de habitacion %, incorrecto, debe formato XXXnnn.nn.nn.Hnn!!!', NEW."Code", NEW."Code";
    END IF;
  END IF;

-- Plaza
  IF NEW."Resource_type" = 'plaza' THEN
    IF NOT NEW."Code" ~ '^[A-Z]{3}\w{3}\.\w{2}\.\w{2}\.H\d{2}\.P\d$' THEN
      EXECUTE 'SET ROLE "' || curr_user || '"';
      RAISE EXCEPTION '!!!Wrong place code %, must have XXXnnn.nn.nn.Hnn.Pn format!!!Código de plaza % incorrecto, debe formato XXXnnn.nn.nn.Hnn.Pn!!!', NEW."Code", NEW."Code";
    END IF;
  	SELECT "Code" INTO code FROM "Resource"."Resource" WHERE id = NEW."Room_id";
  END IF;

  -- Valida el codigo del recurso
  IF code <> SUBSTRING(NEW."Code", 1, LENGTH(code)) THEN
    EXECUTE 'SET ROLE "' || curr_user || '"';
    RAISE EXCEPTION '%', CONCAT('!!!Wrong resource code, must start with ', code, '!!!Código de recurso incorrecto, debe comenzar por ', code, '!!!');
  END IF;

  -- Return
  EXECUTE 'SET ROLE "' || curr_user || '"';
  RETURN NEW;

END;
