       IDENTIFICATION DIVISION.
       PROGRAM-ID. TRUNCNOISE.
      * Amounts with no exact binary value (4.35 * 100 is
      * 434.99999999999994 in f64) keep their last digit when they
      * are stored, and digits that don't fit are still cut.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  A              PIC S9(5)V99 VALUE 4.35.
       01  B              PIC S9(5)V99 VALUE 1.15.
       01  R              PIC S9(5)V99 VALUE 0.
       01  T              PIC S9(5)V9(3) VALUE 0.
       01  I              PIC 9(4) VALUE 0.
       01  SHORT-TEXT     PIC X(3) VALUE SPACES.
       01  LONG-TEXT      PIC X(12) VALUE SPACES.
       PROCEDURE DIVISION.
       MAIN-PARA.
           MOVE A TO R.
           DISPLAY "MOVE     " R.
           COMPUTE R = A + 0.
           DISPLAY "COMPUTE  " R.
           COMPUTE R = 0 - B.
           DISPLAY "NEGATIVE " R.
           COMPUTE R = 0.29 * 1.
           DISPLAY "SMALL    " R.
           COMPUTE R = 99.999.
           DISPLAY "CUT      " R.
           COMPUTE R = 0 - 99.999.
           DISPLAY "CUT NEG  " R.
           COMPUTE R = 1.005 * 1.
           DISPLAY "HALF     " R.
           COMPUTE T = 1023.127 + 0.
           DISPLAY "THREE    " T.
           MOVE 0 TO R.
           PERFORM VARYING I FROM 1 BY 1 UNTIL I > 1000
               ADD 0.29 TO R
           END-PERFORM.
           DISPLAY "SUM      " R.
           MOVE "ABCDEF" TO SHORT-TEXT.
           MOVE "ABCDEF" TO LONG-TEXT.
           DISPLAY "[" SHORT-TEXT "] [" LONG-TEXT "]".
           STOP RUN.
