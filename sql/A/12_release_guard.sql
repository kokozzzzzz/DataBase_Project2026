-- 已有库升级。确认当前数据库并备份后执行。仅替换释放过程，需复核过程执行授权。
-- DROP/CREATE 会隐式提交，请勿在业务事务中执行。
SET NAMES utf8mb4;
DROP PROCEDURE IF EXISTS sp_release_parking_space;
DELIMITER $$
CREATE PROCEDURE sp_release_parking_space(
    IN p_occupancy_id BIGINT UNSIGNED,
    IN p_release_reason VARCHAR(20),
    IN p_now DATETIME,
    OUT p_released TINYINT
)
SQL SECURITY INVOKER
MODIFIES SQL DATA
COMMENT '释放车位占用；未开单的资格同时取消'
BEGIN
    DECLARE v_count INT DEFAULT 0;
    DECLARE v_released_at DATETIME;
    DECLARE v_gun_id BIGINT UNSIGNED;
    DECLARE v_checkin_id BIGINT UNSIGNED;
    DECLARE v_reservation_id BIGINT UNSIGNED;
    DECLARE v_queue_id BIGINT UNSIGNED;
    DECLARE v_status VARCHAR(20);
    DECLARE v_now DATETIME;
    DECLARE v_reason VARCHAR(20);

    SET p_released = 0;
    SET v_now = COALESCE(p_now, NOW());
    SET v_reason = COALESCE(p_release_reason, 'VEHICLE_LEFT');

    IF p_occupancy_id IS NULL OR p_occupancy_id = 0 THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'OCCUPANCY_ID_INVALID';
    END IF;

    IF v_reason NOT IN ('VEHICLE_LEFT', 'STAFF', 'CHECKIN_CANCELLED', 'OTHER') THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'OCCUPANCY_RELEASE_REASON_INVALID';
    END IF;

    SET v_checkin_id = NULL;

    SELECT released_at, gun_id, checkin_id
      INTO v_released_at, v_gun_id, v_checkin_id
      FROM parking_occupancy
     WHERE occupancy_id = p_occupancy_id;

    IF v_checkin_id IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'OCCUPANCY_NOT_FOUND';
    END IF;

    IF v_released_at IS NOT NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'OCCUPANCY_ALREADY_RELEASED';
    END IF;

    -- 锁顺序统一为“资格 -> 占用”，与取消预约/排队、超时释放保持一致。
    SELECT reservation_id, queue_id
      INTO v_reservation_id, v_queue_id
      FROM arrival_checkin
     WHERE checkin_id = v_checkin_id;

    IF v_reservation_id IS NOT NULL THEN
        SELECT status
          INTO v_status
          FROM charging_reservation
         WHERE reservation_id = v_reservation_id
         FOR UPDATE;
    ELSEIF v_queue_id IS NOT NULL THEN
        SELECT status
          INTO v_status
          FROM queue_record
         WHERE queue_id = v_queue_id
         FOR UPDATE;
    END IF;

    SELECT released_at, gun_id
      INTO v_released_at, v_gun_id
      FROM parking_occupancy
     WHERE occupancy_id = p_occupancy_id
     FOR UPDATE;

    IF v_released_at IS NOT NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'OCCUPANCY_ALREADY_RELEASED';
    END IF;

    -- 所有释放原因都必须等待充电结束。锁定读避免开单后仍看到旧快照。
    SELECT COUNT(*)
      INTO v_count
      FROM charging_order
     WHERE active_gun_id = v_gun_id
       FOR UPDATE;

    IF v_count > 0 THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'OCCUPANCY_VEHICLE_STILL_CHARGING';
    END IF;

    SET @a_change_reason = 'RELEASE_PARKING';

    UPDATE parking_occupancy
       SET released_at = v_now,
           release_reason = v_reason
     WHERE occupancy_id = p_occupancy_id
       AND released_at IS NULL;

    IF ROW_COUNT() <> 1 THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'OCCUPANCY_RELEASE_RACE';
    END IF;

    SELECT reservation_id, queue_id
      INTO v_reservation_id, v_queue_id
      FROM arrival_checkin
     WHERE checkin_id = v_checkin_id;

    IF v_reservation_id IS NOT NULL THEN
        SELECT status
          INTO v_status
          FROM charging_reservation
         WHERE reservation_id = v_reservation_id
         FOR UPDATE;

        IF v_status = 'CHECKED_IN' THEN
            SET @a_change_reason = 'LEFT_WITHOUT_CHARGING';
            UPDATE charging_reservation
               SET status = 'CANCELLED',
                   cancelled_at = v_now,
                   cancel_reason = 'LEFT_WITHOUT_CHARGING'
             WHERE reservation_id = v_reservation_id
               AND status = 'CHECKED_IN';
        END IF;
    ELSEIF v_queue_id IS NOT NULL THEN
        SELECT status
          INTO v_status
          FROM queue_record
         WHERE queue_id = v_queue_id
         FOR UPDATE;

        IF v_status = 'CHECKED_IN' THEN
            SET @a_change_reason = 'LEFT_WITHOUT_CHARGING';
            UPDATE queue_record
               SET status = 'CANCELLED',
                   cancelled_at = v_now,
                   cancel_reason = 'LEFT_WITHOUT_CHARGING'
             WHERE queue_id = v_queue_id
               AND status = 'CHECKED_IN';
        END IF;
    END IF;

    SET p_released = 1;
END$$
DELIMITER ;
