-- Additive, safe to run again. Legacy clients maintain exactly one membership.
CREATE TABLE IF NOT EXISTS memberships(
 owner TEXT NOT NULL REFERENCES subs(owner) ON DELETE CASCADE,
 grp TEXT NOT NULL, since INTEGER NOT NULL, PRIMARY KEY(owner,grp)
);
CREATE INDEX IF NOT EXISTS group_audience ON memberships(grp,since);
CREATE TABLE IF NOT EXISTS push_versions(
 owner TEXT PRIMARY KEY, seq INTEGER NOT NULL, token TEXT NOT NULL, updated INTEGER NOT NULL
);
CREATE TRIGGER IF NOT EXISTS legacy_insert AFTER INSERT ON subs
 WHEN NEW.grp <> '@v2' BEGIN
 INSERT OR IGNORE INTO memberships VALUES(NEW.owner,NEW.grp,NEW.since);
END;
CREATE TRIGGER IF NOT EXISTS legacy_update AFTER UPDATE OF grp,since ON subs
 WHEN NEW.grp <> '@v2' BEGIN
 DELETE FROM memberships WHERE owner=NEW.owner;
 INSERT INTO memberships VALUES(NEW.owner,NEW.grp,NEW.since);
END;
CREATE TRIGGER IF NOT EXISTS clear_groups AFTER DELETE ON subs BEGIN
 DELETE FROM memberships WHERE owner=OLD.owner;
END;
INSERT OR IGNORE INTO memberships SELECT owner,grp,since FROM subs WHERE grp <> '@v2';
