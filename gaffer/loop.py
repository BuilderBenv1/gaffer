"""One lesson, start to finish: the same enquiry priced before and after Gaffer hears how a job went.

The problem is new to the shop's memory. The two enquiries describe it in different words.
"""
JOB = dict(id="J2001", date="2026-12-14", type="balustrade", size=14, quoted_hours=28.4, actual_hours=39.6,
    enquiry="Quote please for a balustrade, 14 metres, site in Bakewell. It is a listed building, so nothing can be drilled into the stonework.")
NOTE = dict(job_id="J2001", date="2026-12-14", by="site lead",
    text="Couldn't bolt to the wall at all. Ended up making a freestanding frame with a weighted base, lost a day and a half.")
NEXT = dict(id="J2002", date="2026-12-21", type="staircase", size=12, standard_hours=39.2,
    enquiry="Quote please for a staircase, 12 treads, site in Matlock. The conservation officer says the old walls must not be touched.")
