       IDENTIFICATION DIVISION.
       PROGRAM-ID. MISSINGFILE.
      * OPEN INPUT of a missing file must be reported, not swallowed
      * (cobol2rust#33): the ASSIGN literal below names a file that is
      * never written, so the OPEN fails at runtime.
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT NO-SUCH-FILE ASSIGN TO "no-such-file.dat".
       DATA DIVISION.
       FILE SECTION.
       FD NO-SUCH-FILE.
       01 NREC PIC X(20).
       PROCEDURE DIVISION.
           OPEN INPUT NO-SUCH-FILE.
           STOP RUN.
