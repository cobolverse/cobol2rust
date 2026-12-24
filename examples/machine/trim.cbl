      * machine backend: FUNCTION TRIM (both ends, LEADING, TRAILING;
      * all spaces trim to nothing) and FUNCTION STORED-CHAR-LENGTH,
      * nested in other functions and as MOVE / STRING / COMPUTE operands.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. MTRIM.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 X                 PIC X(10) VALUE "  ab c    ".
       01 Y                 PIC X(12).
       01 NAMES.
          05 NM             PIC X(8) OCCURS 3.
       01 I                 PIC 9.
       01 N                 PIC 9(4).
       01 E                 PIC -(5)9.
       01 OUT-LINE          PIC X(40).
       01 PTR               PIC 99.
       PROCEDURE DIVISION.
           DISPLAY "[" FUNCTION TRIM(X) "]"
           DISPLAY "[" FUNCTION TRIM(X LEADING) "]"
           DISPLAY "[" FUNCTION TRIM(X TRAILING) "]"
           COMPUTE N = FUNCTION STORED-CHAR-LENGTH(X)
           DISPLAY "stored length " N
           COMPUTE N = FUNCTION LENGTH(FUNCTION TRIM(X))
           DISPLAY "trimmed length " N
           MOVE FUNCTION TRIM(X) TO Y
           DISPLAY "[" Y "]"
           DISPLAY "[" FUNCTION UPPER-CASE(FUNCTION TRIM(X)) "]"
           MOVE -42 TO E
           DISPLAY "[" FUNCTION TRIM(E) "]"
           MOVE "ann" TO NM(1)
           MOVE " bo" TO NM(2)
           MOVE "carla" TO NM(3)
           MOVE SPACES TO OUT-LINE
           MOVE 1 TO PTR
           PERFORM VARYING I FROM 1 BY 1 UNTIL I > 3
               STRING FUNCTION TRIM(NM(I)) DELIMITED BY SIZE
                      "," DELIMITED BY SIZE
                   INTO OUT-LINE WITH POINTER PTR
           END-PERFORM
           DISPLAY "[" OUT-LINE "] " PTR
           MOVE SPACES TO X
           DISPLAY "[" FUNCTION TRIM(X) "]"
           DISPLAY "[" FUNCTION TRIM(X LEADING) "]"
           DISPLAY "[" FUNCTION TRIM(X TRAILING) "]"
           COMPUTE N = FUNCTION LENGTH(FUNCTION TRIM(X))
           DISPLAY "trimmed length " N
           COMPUTE N = FUNCTION STORED-CHAR-LENGTH(X)
           DISPLAY "stored length " N
           STOP RUN.
