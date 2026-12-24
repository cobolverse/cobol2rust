      * modfunc.cbl -- FUNCTION MOD (cobol2rust#36).  GnuCOBOL 3.2's MOD
      * takes the sign of the divisor (floor modulo) and gives 0 for a
      * zero divisor; the machine runtime's fmod/qfmod already agreed.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. MODFUNC.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  DICE    PIC 9(9) VALUE 100.
       01  A       PIC S9(4) VALUE -7.
       01  B       PIC S9(4) VALUE 3.
       01  E       PIC S9(4) VALUE -3.
       01  C       PIC S9(9)V99 VALUE 7.5.
       01  R       PIC -ZZZZZZZZZ9.99.
       PROCEDURE DIVISION.
           COMPUTE DICE = FUNCTION MOD(DICE * 171 + 11213, 53125)
           DISPLAY DICE
           COMPUTE R = FUNCTION MOD(A, B)
           DISPLAY "mod(-7,3)  =" R
           COMPUTE R = FUNCTION MOD(B, A)
           DISPLAY "mod(3,-7)  =" R
           COMPUTE R = FUNCTION MOD(A, E)
           DISPLAY "mod(-7,-3) =" R
           COMPUTE R = FUNCTION MOD(C, B)
           DISPLAY "mod(7.5,3) =" R
           COMPUTE R = FUNCTION MOD(A, 0)
           DISPLAY "mod(-7,0)  =" R
           STOP RUN.
