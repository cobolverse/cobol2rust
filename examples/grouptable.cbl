       IDENTIFICATION DIVISION.
       PROGRAM-ID. GROUPTABLE.
      * cobol2rust#10: OCCURS on a group item. Each field of the group
      * is subscripted like an elementary table; a whole element can be
      * moved, initialized and displayed.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 TBL.
           05 ENT OCCURS 3.
               10 E-A              PIC X(2).
               10 E-N              PIC 9(3) VALUE 5.
               10 E-SUB.
                   15 E-C          PIC X VALUE "-".
       01 I                        PIC 9 VALUE 2.
       01 J                        PIC 9.
       01 SAVE-ENT.
           05 S-A                  PIC X(2).
           05 S-N                  PIC 9(3).
           05 S-C                  PIC X.
       01 WIDE                     PIC X(18).
       01 ONE                      PIC X(6).
       PROCEDURE DIVISION.
           MOVE "AB" TO E-A(I)
           MOVE 7 TO E-N(I)
           DISPLAY E-A(I) E-N(I)
           PERFORM VARYING J FROM 1 BY 1 UNTIL J > 3
               DISPLAY "[" ENT(J) "]"
           END-PERFORM
           MOVE ENT(2) TO ENT(3)
           MOVE "Z" TO E-C(3)
           MOVE ENT(3) TO SAVE-ENT
           DISPLAY S-A S-N S-C
           INITIALIZE ENT(2)
           DISPLAY "[" ENT(2) "][" ENT(3) "]"
           MOVE SAVE-ENT TO ENT(1)
           ADD 1 TO E-N(1)
           IF E-A(1) = "AB" AND E-N(1) = 8
               DISPLAY "ENT1 " E-A(1) E-N(1) E-C(1)
           END-IF
           SET J TO 1
           SEARCH ENT VARYING J
               AT END DISPLAY "NOT FOUND"
               WHEN E-C(J) = "Z" AND J > 1
                   DISPLAY "Z AT " J
           END-SEARCH
           MOVE TBL TO WIDE
           DISPLAY "[" WIDE "]"
           MOVE ENT(3) TO ONE
           DISPLAY "[" ONE "]"
           MOVE "xy123Q" TO ENT(2)
           DISPLAY E-A(2) E-N(2) E-C(2)
           MOVE ALL "9" TO ENT(1)
           DISPLAY "[" ENT(1) "]"
           MOVE "ab001cde002fgh003i" TO TBL
           DISPLAY E-A(1) E-N(3) E-C(2)
           STOP RUN.
