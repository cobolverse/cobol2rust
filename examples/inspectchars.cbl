      * INSPECT ... FOR CHARACTERS (audit T07): counts the whole field
      * (GnuCOBOL counts padding spaces too); ALL/LEADING alongside.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. INSPECTCHARS.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 S PIC X(10) VALUE "  AABAA".
       01 C1 PIC 9(2) VALUE 0.
       01 C2 PIC 9(2) VALUE 0.
       01 C3 PIC 9(2) VALUE 0.
       PROCEDURE DIVISION.
           INSPECT S TALLYING C1 FOR ALL "A".
           INSPECT S TALLYING C2 FOR LEADING " ".
           INSPECT S TALLYING C3 FOR CHARACTERS.
           DISPLAY C1 " " C2 " " C3.
           STOP RUN.
