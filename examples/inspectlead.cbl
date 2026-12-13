      * INSPECT ... LEADING counts and replaces every leading copy, not
      * just the first (audit T07, T08). Expected output verified against
      * GnuCOBOL 3.1.2.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. INSPECTLEAD.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 S          PIC X(10) VALUE "  AABAA".
       01 Z          PIC X(8)  VALUE "000120".
       01 P          PIC X(8)  VALUE "ababxab".
       01 C1         PIC 99 VALUE 0.
       01 C2         PIC 99 VALUE 0.
       01 C3         PIC 99 VALUE 0.
       01 C4         PIC 99 VALUE 0.
       PROCEDURE DIVISION.
           INSPECT S TALLYING C1 FOR LEADING " ".
           INSPECT S TALLYING C2 FOR ALL "A".
           INSPECT Z TALLYING C3 FOR LEADING "0".
           INSPECT P TALLYING C4 FOR LEADING "ab".
           DISPLAY C1 " " C2 " " C3 " " C4.
           INSPECT Z REPLACING LEADING "0" BY "*".
           DISPLAY "[" Z "]".
           INSPECT P REPLACING LEADING "ab" BY "XY".
           DISPLAY "[" P "]".
           INSPECT S REPLACING FIRST "A" BY "q".
           DISPLAY "[" S "]".
           STOP RUN.
