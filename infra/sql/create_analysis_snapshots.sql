-- Creates the table that holds the Analyses. Run it once, by hand, as a database administrator.
-- Running it again does nothing, and it never touches another table.

IF OBJECT_ID(N'dbo.analysis_snapshots') IS NULL
    CREATE TABLE dbo.analysis_snapshots (
        -- Binary, so that upper and lower case letters are different, as they are in memory.
        id nvarchar(32) COLLATE Latin1_General_100_BIN2 NOT NULL,
        created_at datetimeoffset(0) NOT NULL,
        -- Up to 255 characters, but SQL Server counts an emoji as two.
        source_file nvarchar(510) NOT NULL,
        schema_version nvarchar(20) NOT NULL,
        -- JSON as UTF-8. It holds any character, and needs half the space and memory of nvarchar.
        snapshot varchar(max) COLLATE Latin1_General_100_BIN2_UTF8 NOT NULL,

        CONSTRAINT pk_analysis_snapshots PRIMARY KEY NONCLUSTERED (id),

        -- Clustered: the rows themselves are kept in order of age. Old ones are then deleted from
        -- one end, without reading the others, however many there are.
        INDEX ix_analysis_snapshots_created_at CLUSTERED (created_at)
    );
