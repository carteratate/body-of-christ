-- An account keeps its address, takes only that address's Google sign-in, and loses neither its
-- password's nor Google's way in but through the API. The site offers none of these changes, but
-- Supabase's server can make each for anyone with a session: with confirmation emails off, a link
-- sent to the account's present address is enough to move it, and its "manual linking" setting
-- opens the rest. What these refuse, that server answers with an error.
SET LOCAL lock_timeout = '2s';

CREATE FUNCTION public.guard_account_address() RETURNS trigger
LANGUAGE plpgsql SET search_path = '' AS $$
BEGIN
    IF NEW.email_change <> '' AND NEW.email_change IS DISTINCT FROM OLD.email_change
       AND NEW.deleted_at IS NULL THEN
        RAISE EXCEPTION 'an account keeps its address';
    END IF;
    -- Supabase's server writes this column whole at each Google sign-in, as it read it a moment
    -- before: what the API has noted in between stays.
    IF NEW.deleted_at IS NULL AND OLD.raw_app_meta_data ?| ARRAY['password_removed', 'password_kept'] THEN
        NEW.raw_app_meta_data := (
            SELECT jsonb_object_agg(key, value) FROM jsonb_each(OLD.raw_app_meta_data)
            WHERE key IN ('password_removed', 'password_kept')) || coalesce(NEW.raw_app_meta_data, '{}');
    END IF;
    -- A change of password that was under way when the owner removed it
    -- (services/api/app/routes/account.py) would put one back. That server lets none run so long.
    IF NEW.encrypted_password <> '' AND OLD.encrypted_password IS NULL
       AND (NEW.raw_app_meta_data #>> '{password_removed,at}')::bigint
           > extract(epoch FROM clock_timestamp()) - 30 THEN
        RAISE EXCEPTION 'this password has just been removed';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER guard_account_address BEFORE UPDATE ON auth.users
    FOR EACH ROW EXECUTE FUNCTION public.guard_account_address();

CREATE FUNCTION public.guard_account_identities() RETURNS trigger
LANGUAGE plpgsql SET search_path = '' AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.provider = 'google' AND lower(NEW.identity_data ->> 'email') IS DISTINCT FROM
           (SELECT lower(email) FROM auth.users WHERE id = NEW.user_id) THEN
            RAISE EXCEPTION 'this Google account has another address';
        END IF;
        RETURN NEW;
    END IF;
    -- Deleting the account takes its identities along, by then without it. And Supabase's server
    -- drops those of an account that was invited and never confirmed.
    IF current_user = 'supabase_auth_admin' AND EXISTS (
        SELECT 1 FROM auth.users WHERE id = OLD.user_id AND email_confirmed_at IS NOT NULL) THEN
        RAISE EXCEPTION 'an account keeps its ways in';
    END IF;
    RETURN OLD;
END
$$;
CREATE TRIGGER guard_account_identities BEFORE INSERT OR DELETE ON auth.identities
    FOR EACH ROW EXECUTE FUNCTION public.guard_account_identities();
