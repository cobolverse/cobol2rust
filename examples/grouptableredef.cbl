       IDENTIFICATION DIVISION.
       PROGRAM-ID. GROUPTABLEREDEF.
      * cobol2rust#10: a group table inside a record that uses
      * REDEFINES, so its elements sit at the group's stride.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 R.
           05 ENT OCCURS 2.
               10 A                PIC X.
               10 N                PIC 9.
       01 R2 REDEFINES R           PIC X(4).
       PROCEDURE DIVISION.
           MOVE "a1b2" TO R2
           DISPLAY A(2) N(2)
           MOVE "Q" TO A(1)
           MOVE 7 TO N(2)
           DISPLAY R2
           STOP RUN.
