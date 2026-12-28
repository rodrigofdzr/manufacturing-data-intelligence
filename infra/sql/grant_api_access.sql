-- Lets the API use its table and nothing else. Run it after create_analysis_snapshots.sql.
-- First replace every API_IDENTITY_NAME with the name of the API's managed identity.
-- Running it again changes nothing.

-- Only the server's Microsoft Entra administrator can add a user from Microsoft Entra ID.
IF DATABASE_PRINCIPAL_ID(N'API_IDENTITY_NAME') IS NULL
    CREATE USER [API_IDENTITY_NAME] FROM EXTERNAL PROVIDER;

GRANT SELECT, INSERT, DELETE ON dbo.analysis_snapshots TO [API_IDENTITY_NAME];
