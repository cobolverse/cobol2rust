      * machine backend: level-78 and CONSTANT entries (numeric,
      * alphanumeric, hexadecimal) take no storage; their uses are the
      * literal, in COMPUTE, IF, EVALUATE, MOVE, DISPLAY, PERFORM and CALL.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. MCONSTS.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       78 MAX-ITEMS                 VALUE 3.
       78 STATE-GONE                VALUE -1.
       78 GREETING                  VALUE "hello".
       78 TAG-B                     VALUE X"42".
       01 SCALE CONSTANT AS 10.
       01 N                         PIC S9(4).
       01 I                         PIC 9(2).
       01 T                         PIC X.
       01 W                         PIC X(8).
       PROCEDURE DIVISION.
           COMPUTE N = MAX-ITEMS * SCALE + STATE-GONE
           DISPLAY "n " N
           MOVE STATE-GONE TO N
           IF N = STATE-GONE
               DISPLAY "gone"
           END-IF
           PERFORM VARYING I FROM 1 BY 1 UNTIL I > MAX-ITEMS
               DISPLAY "item " I
           END-PERFORM
           MOVE GREETING TO W
           DISPLAY "[" W "] " GREETING
           MOVE TAG-B TO T
           EVALUATE T
               WHEN TAG-B DISPLAY "tag B"
               WHEN OTHER DISPLAY "other"
           END-EVALUATE
           CALL "SHOW" USING BY CONTENT GREETING
           STOP RUN.
       END PROGRAM MCONSTS.

       IDENTIFICATION DIVISION.
       PROGRAM-ID. SHOW.
       DATA DIVISION.
       LINKAGE SECTION.
       01 LK-TEXT                   PIC X(5).
       PROCEDURE DIVISION USING LK-TEXT.
           DISPLAY "show " LK-TEXT
           GOBACK.
       END PROGRAM SHOW.
