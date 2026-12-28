# Group production by machine

Every record comes from a machine, so Machine is the aggregate root and holds the counts for each Product it makes. Per-product figures are derived by adding up the machines. Storing totals for both would be quicker to read, but the two could drift apart.
