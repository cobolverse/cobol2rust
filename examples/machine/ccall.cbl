      *> cobc: -fstatic-call
      * machine backend with -fstatic-call (or --static-call): a CALL of
      * a name that is no COBOL program in the run unit calls the C
      * function of that name. BY VALUE passes the number, BY REFERENCE
      * the item's address (the C function writes into COBOL memory),
      * BY CONTENT a copy's; RETURNING takes C's int, RETURNING a POINTER
      * the whole pointer, and without RETURNING the int goes to
      * RETURN-CODE.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. CCALL.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  N            BINARY-LONG.
       01  NUM-TXT.
           05  FILLER   PIC X(4) VALUE "2324".
           05  FILLER   PIC X VALUE X"00".
       01  TEAPOT.
           05  FILLER   PIC X(3) VALUE "418".
           05  FILLER   PIC X VALUE X"00".
       01  TXT.
           05  FILLER   PIC X(10) VALUE "coffee pot".
           05  FILLER   PIC X(2) VALUE LOW-VALUES.
       01  BUF          PIC X(12) VALUE ALL "-".
       01  PTR          USAGE POINTER.
       01  PTR-N REDEFINES PTR BINARY-DOUBLE.
       01  PTR2         USAGE POINTER.
       01  PTR2-N REDEFINES PTR2 BINARY-DOUBLE.
       01  GAP          BINARY-DOUBLE.
       PROCEDURE DIVISION.
           CALL "abs" USING BY VALUE -42 RETURNING N
           DISPLAY "abs(-42) = " N
           CALL "atoi" USING BY REFERENCE NUM-TXT RETURNING N
           DISPLAY "atoi = " N
           CALL "atoi" USING BY CONTENT TEAPOT RETURNING N
           DISPLAY "atoi BY CONTENT = " N
           CALL "memcpy" USING BY REFERENCE BUF BY REFERENCE TXT
               BY VALUE 6 RETURNING PTR
           DISPLAY "after memcpy: " BUF
           CALL "memset" USING BY REFERENCE BUF BY VALUE 42 BY VALUE 3
               RETURNING PTR
           DISPLAY "after memset: " BUF
           CALL "memchr" USING BY REFERENCE TXT BY VALUE 112 BY VALUE 12
               RETURNING PTR
           CALL "memchr" USING BY REFERENCE TXT BY VALUE 99 BY VALUE 12
               RETURNING PTR2
           SUBTRACT PTR2-N FROM PTR-N GIVING GAP
           DISPLAY "'p' is this far past 'c': " GAP
           CALL "abs" USING BY VALUE -7
           DISPLAY "RETURN-CODE = " RETURN-CODE
           MOVE 0 TO RETURN-CODE
           STOP RUN.
