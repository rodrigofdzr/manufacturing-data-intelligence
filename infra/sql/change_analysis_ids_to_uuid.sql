-- Changes the IDs of an existing table from 32 digits of text to `uniqueidentifier`. Run it once, by
-- hand, as a database administrator. A table made by the current create_analysis_snapshots.sql
-- doesn't need it.
-- Every Analysis keeps its ID, and the API keeps its permissions, because the table stays the same
-- one. Running it again does nothing, and it never touches another table.
-- An API from before this change can't use the new table, and a newer one can't use the old table.

-- Any error undoes everything, so the table is never left half changed.
SET XACT_ABORT ON;

IF EXISTS (
    SELECT * FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_SCHEMA = N'dbo' AND TABLE_NAME = N'analysis_snapshots'
        AND COLUMN_NAME = N'id' AND DATA_TYPE = N'nvarchar'
)
BEGIN
    BEGIN TRANSACTION;

    -- A column can't change its type while it is part of a key.
    ALTER TABLE dbo.analysis_snapshots DROP CONSTRAINT pk_analysis_snapshots;

    -- SQL Server only converts text with dashes, so make room for four of them and add them. They
    -- go in from the end, so that each one leaves the earlier positions as they are.
    ALTER TABLE dbo.analysis_snapshots ALTER COLUMN id nvarchar(36) NOT NULL;
    UPDATE dbo.analysis_snapshots
    SET id = STUFF(STUFF(STUFF(STUFF(id, 21, 0, N'-'), 17, 0, N'-'), 13, 0, N'-'), 9, 0, N'-');

    ALTER TABLE dbo.analysis_snapshots ALTER COLUMN id uniqueidentifier NOT NULL;
    ALTER TABLE dbo.analysis_snapshots
        ADD CONSTRAINT pk_analysis_snapshots PRIMARY KEY NONCLUSTERED (id);

    COMMIT;
END;
