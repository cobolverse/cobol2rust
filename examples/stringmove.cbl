       IDENTIFICATION DIVISION.
       PROGRAM-ID. STRINGMOVE.
      * cobol2rust#41: MOVE of a String field into a table element
      * inside a loop moved the String out of the source (E0382 on the
      * next iteration); the source must survive the move.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 A PIC X(5) VALUE "HELLO".
       01 TBL.
          05 T OCCURS 3 TIMES PIC X(5).
       01 C PIC X(5).
       01 D PIC X(5).
       01 I PIC 9(2) VALUE 0.
       PROCEDURE DIVISION.
           PERFORM VARYING I FROM 1 BY 1 UNTIL I > 3
               MOVE A TO T(I)
           END-PERFORM
           DISPLAY "[" T(1) "][" T(2) "][" T(3) "]"
           MOVE A TO C
           MOVE T(2) TO D
           DISPLAY "[" C "][" D "]"
           DISPLAY "[" A "]"
           STOP RUN.
