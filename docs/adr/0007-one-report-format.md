# Use one format for the report file and the API summary

The command line's results file and the API's summary endpoint have the same structure. The web page can therefore show the sample from a static file while the API is asleep, and never calculates metrics itself. The cost is that a change to the format affects all three.
