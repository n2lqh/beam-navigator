-- Path profiles (owner, 2026-12-17): the operator's antenna height and note per band,
-- kept per operator profile, and the default far-end antenna height per profile.
-- far_end_height_m NULL means the default for the profile's units (30 ft or 10 m).

ALTER TABLE operator_profile ADD COLUMN far_end_height_m REAL;

CREATE TABLE antenna (
  profile_id INTEGER NOT NULL REFERENCES operator_profile (id) ON DELETE CASCADE,
  band TEXT NOT NULL REFERENCES band (name) ON DELETE CASCADE ON UPDATE CASCADE,
  height_m REAL NOT NULL CHECK (height_m >= 0),
  note TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (profile_id, band)
);
